import { Row, useApp } from "../components/ui";
import { Appearance } from "../components/appearance";
import { LocalConnection, localProfile } from "./local-connection";
import { Logo } from "../components/logo";
import { current } from "../services/domain";
export function Access({
  base,
  home,
  enter,
  error,
}: {
  base: string;
  home: string;
  enter: (id?: string) => void;
  error?: string;
}) {
  const local = localProfile(base);
  return (
    <main className="welcome access">
      <section className="panel">
        <div className="between">
          <a className="brand" href={home}>
            <Logo />
            ProjectBrain
          </a>
          <Appearance />
        </div>
        {local ? (
          <>
            <h1>Local workspace</h1>
            <p>
              Open your shared profile on this Mac. Projects are saved in your
              local database.
            </p>
            <LocalConnection />
          </>
        ) : (
          <>
            <h1>Welcome back</h1>
            <p>{"Continue through your organization’s sign-in service."}</p>
            {error && <p role="alert">{error}</p>}
            {
              <div className="row">
                <a className="primary pill" href={base + "/auth/login"}>
                  Sign in
                </a>
                <button onClick={() => enter()}>Check session</button>
              </div>
            }
          </>
        )}
      </section>
    </main>
  );
}
export function Invitations() {
  const { p, send } = useApp();
  if (current(p).role !== "Owner") return null;
  return (
    <>
      {p.invitations.map((x) => {
        const item = p.access?.find((a) => x === a.email + " · " + a.role);
        return (
          <section className="subcard" key={x}>
            <strong>{x}</strong>
            <small>Pending · no automatic email</small>
            {item && (
              <>
                <div className="row">
                  <button
                    className="danger"
                    onClick={() =>
                      send({
                        type: "invitationActions",
                        action: "revoke",
                        code: item.code,
                      })
                    }
                  >
                    Revoke
                  </button>
                </div>
              </>
            )}
          </section>
        );
      })}
    </>
  );
}
export function Onboarding() {
  const { p, show, go } = useApp();
  if (p.tasks.length || current(p).role !== "Owner") return null;
  return (
    <section className="panel">
      <h2>Set up {p.name}</h2>
      <p>{p.zone} · Start with a small team and an approved requirement.</p>
      <Row
        title="Invite the team"
        sub={
          p.members.length + " members · " + p.invitations.length + " pending"
        }
        on={() => show({ name: "Invite member" })}
      />
      <Row
        title="Review skills and working hours"
        on={() => go("Team capacity")}
      />
      <Row title="Define scope and plan tasks" on={() => go("Requirements")} />
      <Row
        title="Set your definition of done"
        on={() => go("Testing & release")}
      />
    </section>
  );
}
