"""Local allocation with bounded lookahead and eight-hour weekday windows."""
from datetime import date
from decimal import Decimal
from heapq import heappop, heappush
from functools import lru_cache
import os


def workday_hours() -> int:
    raw = os.environ.get("PB_WORKDAY_HOURS", "8").strip()
    try:
        return max(1, min(24, int(raw)))
    except ValueError:
        return 8


@lru_cache(maxsize=4096)
def work_boundary(iso, inclusive, hours=8):
    days = date.fromisoformat(iso).toordinal() - 1 + inclusive
    weeks, rest = divmod(days, 7)
    return (5 * weeks + min(rest, 5)) * hours


def window(task):
    hours = workday_hours()
    return (work_boundary(task["start"], False, hours), work_boundary(task["date"], True, hours),
            Decimal(str(task["hours"])))


def fits(windows):
    """Earliest-deadline-first simulation, allowing work to split across days."""
    waiting = []
    clock = 0
    for start, end, effort in sorted(windows):
        while waiting and clock < start:
            due, remaining = heappop(waiting)
            used = min(start - clock, remaining)
            clock += used
            if clock > due:
                return False
            if remaining > used:
                heappush(waiting, (due, remaining - used))
        clock = max(clock, start)
        heappush(waiting, (end, effort))
    while waiting:
        due, remaining = heappop(waiting)
        clock += remaining
        if clock > due:
            return False
    return True


def rank_jobs(jobs):
    return sorted(jobs, key=lambda j: (
        j[0]["priority"] != "High", len(j[1]), j[0]["date"], j[0]["id"]))


def score(state, totals):
    high, chosen, available, _ = state
    pressure = sum((1 - available[k] / total)**2
                   for k, total in totals.items() if total > 0)
    return (-high, -len(chosen), pressure, chosen)


def plan(jobs, free, totals, booked, width=64):
    """Keep the best partial plans. A width of one gives a greedy baseline."""
    # Each state contains high-priority count, assignments, free hours and windows.
    states = [(0, (), free, booked)]

    ranked = rank_jobs(jobs)
    for task, candidates in ranked:
        slot = window(task)
        expanded = list(states)
        for high, chosen, available, windows in states:
            if len(chosen) >= 100:
                continue
            for owner in candidates:
                if slot[2] > available[owner]:
                    continue
                updated = windows[owner] + (slot,)
                if fits(updated):
                    expanded.append((high + (task["priority"] == "High"),
                                     chosen + ((task["id"], owner),),
                                     {**available, owner: available[owner] - slot[2]},
                                     {**windows, owner: updated}))
        states = sorted(expanded, key=lambda state: score(state, totals))[:width]
    return states[0][1]


def optimize(jobs, free, totals, booked, budget=12000):
    """Seed with beam search, then certify small instances by branch and bound.

    Optimise high-priority count, total count and finally squared utilisation.
    The deterministic node budget makes preview and confirmation reproducible.
    """
    ranked = rank_jobs(jobs)
    pairs = sum(len(owners) for _, owners in ranked)
    width = max(1, min(64, 4096 // max(1, pairs)))
    greedy = plan(ranked, free, totals, booked, 1)
    beam = plan(ranked, free, totals, booked, width) if width > 1 else greedy
    tasks = {t["id"]: t for t, _ in ranked}

    def evaluate(chosen):
        available = free.copy()
        for key, owner in chosen:
            available[owner] -= Decimal(str(tasks[key]["hours"]))
        high = sum(tasks[key]["priority"] == "High" for key, _ in chosen)
        return score((high, chosen, available, None), totals)

    best = min(evaluate(greedy), evaluate(beam))
    if len(ranked) > 18 or pairs > 72:
        if budget >= 100:
            cp_chosen, cp_complete = cpsat_plan(ranked, free, totals, booked)
            if cp_chosen is not None and evaluate(cp_chosen) < best:
                best = evaluate(cp_chosen)
            return best[-1], greedy, cp_complete
        return best[-1], greedy, False
    slots = [window(t) for t, _ in ranked]
    remaining_high = [0] * (len(ranked) + 1)
    for i in reversed(range(len(ranked))):
        remaining_high[i] = remaining_high[i+1] + (ranked[i][0]["priority"] == "High")
    available, windows = free.copy(), booked.copy()

    def search(i, chosen, high):
        nonlocal best, budget
        # Even if every remaining task fits, can this branch improve the counts?
        if (high + remaining_high[i], len(chosen) + len(ranked) - i) < (-best[0], -best[1]):
            return True
        if budget <= 0:
            return False
        budget -= 1
        if i == len(ranked):
            best = min(best, score((high, chosen, available, windows), totals))
            return True
        task, owners = ranked[i]
        slot = slots[i]
        for owner in owners:
            if slot[2] > available[owner]:
                continue
            previous = windows[owner]
            updated = previous + (slot,)
            if not fits(updated):
                continue
            windows[owner] = updated
            available[owner] -= slot[2]
            complete = search(i+1, chosen + ((task["id"], owner),), high + (task["priority"] == "High"))
            available[owner] += slot[2]
            windows[owner] = previous
            if not complete:
                return False
        return search(i+1, chosen, high)

    allow_solver = budget >= 100
    complete = search(0, (), 0)
    if not complete and allow_solver:
        cp_chosen, cp_complete = cpsat_plan(ranked, free, totals, booked)
        if cp_chosen is not None and evaluate(cp_chosen) < best:
            best = evaluate(cp_chosen)
        return best[-1], greedy, cp_complete
    return best[-1], greedy, complete


def cpsat_plan(jobs, free, totals, booked, time_limit=2.0):
    """Exact coordinated assignment via OR-Tools CP-SAT with time-slot flow checks."""
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return None, False

    ranked = rank_jobs(jobs)
    if not ranked:
        return (), True

    owners = sorted(free)
    slots = [window(t) for t, _ in ranked]
    # CP-SAT needs integers. Keep the validated beam plan if exact scaling
    # would require excessive precision or the interval model is too large.
    values = [*free.values(), *totals.values(), *(w[2] for w in slots)]
    values.extend(w[2] for windows in booked.values() for w in windows)
    places = max(0, max(-Decimal(str(v)).normalize().as_tuple().exponent for v in values))
    if places > 6:
        return None, False
    scale = 10 ** places

    def scaled(value):
        return int(Decimal(str(value)) * scale)

    efforts = [scaled(w[2]) for w in slots]
    free_scaled = {o: scaled(free[o]) for o in owners}
    total_scaled = {o: scaled(totals[o]) for o in owners}
    sizes = {o: len(booked.get(o, ())) for o in owners}
    for _, candidates in ranked:
        for o in candidates:
            if o in sizes:
                sizes[o] += 1
    if sum(size ** 2 for size in sizes.values()) > 300_000:
        return None, False

    def setup(fix_high=None, fix_total=None):
        model = cp_model.CpModel()
        assign = {}
        for i, (t, cand) in enumerate(ranked):
            task_vars = []
            for o in cand:
                if o in free_scaled and efforts[i] <= free_scaled[o]:
                    assign[(i, o)] = model.NewBoolVar(f"x_{i}_{o}")
                    task_vars.append(assign[(i, o)])
            if task_vars:
                model.Add(sum(task_vars) <= 1)

        used_vars = {}
        for o in owners:
            eligible = [i for i, (_, cand) in enumerate(ranked) if (i, o) in assign]
            prior_used = max(0, total_scaled[o] - free_scaled[o])
            if not eligible:
                used_vars[o] = model.NewConstant(prior_used)
                continue
            owner_effort = sum(efforts[i] * assign[(i, o)] for i in eligible)
            model.Add(owner_effort <= free_scaled[o])
            u_var = model.NewIntVar(prior_used, max(prior_used, total_scaled[o]), f"used_{o}")
            model.Add(u_var == prior_used + owner_effort)
            used_vars[o] = u_var

            pts = sorted({p for b in booked.get(o, ()) for p in (b[0], b[1])}
                         | {p for i in eligible for p in (slots[i][0], slots[i][1])})
            book_flows = {b_idx: [] for b_idx in range(len(booked.get(o, ())))}
            task_flows = {i: [] for i in eligible}
            for k in range(len(pts) - 1):
                a, b = pts[k], pts[k + 1]
                cap_k = (b - a) * scale
                in_slot = []
                for b_idx, (bs, be, beff) in enumerate(booked.get(o, ())):
                    if bs <= a and b <= be:
                        beff_s = scaled(beff)
                        var = model.NewIntVar(0, min(cap_k, beff_s), f"bf_{o}_{b_idx}_{k}")
                        book_flows[b_idx].append(var)
                        in_slot.append(var)
                for i in eligible:
                    if slots[i][0] <= a and b <= slots[i][1]:
                        var = model.NewIntVar(0, min(cap_k, efforts[i]), f"tf_{o}_{i}_{k}")
                        task_flows[i].append(var)
                        in_slot.append(var)
                if in_slot:
                    model.Add(sum(in_slot) <= cap_k)
            for b_idx, (_, _, beff) in enumerate(booked.get(o, ())):
                beff_s = scaled(beff)
                model.Add(sum(book_flows[b_idx]) == beff_s)
            for i in eligible:
                model.Add(sum(task_flows[i]) == efforts[i] * assign[(i, o)])

        high_expr = sum(assign[(i, o)] for (i, o) in assign if ranked[i][0]["priority"] == "High")
        count_expr = sum(assign.values())
        model.Add(count_expr <= 100)
        if fix_high is not None:
            model.Add(high_expr == fix_high)
        if fix_total is not None:
            model.Add(count_expr == fix_total)
        return model, assign, used_vars, high_expr, count_expr

    def solve(model):
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.2, time_limit / 2)
        solver.parameters.num_search_workers = 1
        return solver, solver.Solve(model)

    m1, a1, _, h1, c1 = setup()
    m1.Maximize(h1 * 10_000 + c1)
    s1, st1 = solve(m1)
    if st1 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return (), False
    best_high = int(round(s1.Value(h1)))
    best_total = int(round(s1.Value(c1)))

    m2, a2, u2, _, _ = setup(best_high, best_total)
    balance_terms = []
    for o in owners:
        tot = total_scaled[o]
        if tot <= 0 or free_scaled[o] <= 0:
            continue
        norm_u = m2.NewIntVar(0, 1000, f"nu_{o}")
        # Linearized pressure proxy + exact quadratic square on scaled 0..1000 utilization.
        m2.Add(norm_u * tot <= u2[o] * 1000)
        m2.Add((norm_u + 1) * tot > u2[o] * 1000)
        sq = m2.NewIntVar(0, 1_000_000, f"sq_{o}")
        m2.AddMultiplicationEquality(sq, norm_u, norm_u)
        balance_terms.append(sq)
    if balance_terms:
        m2.Minimize(sum(balance_terms))
    s2, st2 = solve(m2)
    chosen_solver, chosen_assign = (s2, a2) if st2 in (cp_model.OPTIMAL, cp_model.FEASIBLE) else (s1, a1)

    chosen = tuple(
        (ranked[i][0]["id"], o)
        for i, (_, cand) in enumerate(ranked)
        for o in cand
        if (i, o) in chosen_assign and chosen_solver.BooleanValue(chosen_assign[(i, o)])
    )
    windows = {o: list(booked.get(o, ())) for o in owners}
    slot_by_id = {ranked[i][0]["id"]: slots[i] for i in range(len(ranked))}
    available = free.copy()
    for tid, o in chosen:
        windows[o].append(slot_by_id[tid])
        available[o] -= slot_by_id[tid][2]
        if available[o] < 0:
            return None, False
    if any(not fits(windows[o]) for o in set(dict(chosen).values())):
        return None, False
    return chosen, (st1 == st2 == cp_model.OPTIMAL)
