import type { DraftSegment } from "./transcript.ts";

export const states = {
  joining: "Joining meeting",
  waiting: "Waiting for the host",
  admitted: "Admitted · waiting for captions",
  capturing: "In call · capture active",
  leaving: "Leave requested",
  processing: "Processing captions",
  finished: "Call finished",
  failed: "Provider failed",
  unconfirmed: "Join unconfirmed · check status before retrying",
  deleted: "Media deletion requested",
};

export type Meeting = {
  session: string;
  host: string;
  created: string;
  state: keyof typeof states;
  delivery?: "pending" | "saved" | "manual";
  source?: string;
  segments?: DraftSegment[];
};

export type MeetingCommand =
  | {
      action: "join";
      url: string;
      session: string;
      consent: true;
      approve_cost: true;
      auto_review?: true;
    }
  | {
      action: "leave" | "status" | "import" | "cancel_delivery";
      session: string;
    }
  | { action: "delete"; session: string; consent: true };

export function ongoing(row: Meeting) {
  return !["finished", "deleted", "failed"].includes(row.state);
}

export function updateSessions(rows: Meeting[], next: Meeting) {
  const others = rows.filter((row) => row.session !== next.session);
  if (next.state === "deleted") return others;
  const { session, host, state, created, delivery, source } = next;
  return [{ session, host, state, created, delivery, source }, ...others];
}
