/**
 * Day-at-work use cases for the landing page. Each moment shows a real
 * work bottleneck, what Ground Control changes, and the outcome.
 */

/** Who benefits most from a moment. */
export type Audience = "Everyone" | "Leadership" | "Engineering";

/** One moment of a typical working day. */
export interface UseCaseMoment {
  /** Stable id, also used as React key. */
  id: string;
  /** Clock time shown on the timeline. */
  time: string;
  /** Short title of the moment. */
  title: string;
  /** Who this moment speaks to. */
  audience: Audience;
  /** The everyday friction. */
  bottleneck: string;
  /** What the visitor does with Ground Control instead. */
  withApp: string;
  /** The measurable or felt result. */
  outcome: string;
  /** Which Ground Control mode is used. */
  mode: string;
}

/** A typical day, in order. */
export const DAY_AT_WORK: readonly UseCaseMoment[] = [
  {
    id: "inbox",
    time: "08:45",
    title: "Clearing the inbox",
    audience: "Everyone",
    bottleneck: "Forty emails waiting. Each reply gets typed, reread and softened before sending.",
    withApp:
      "Hold Option and say what you mean. Professional mode turns it into a polite reply.",
    outcome: "Inbox done before the first coffee is cold.",
    mode: "Professional",
  },
  {
    id: "meeting",
    time: "10:30",
    title: "Meeting notes",
    audience: "Leadership",
    bottleneck: "Decisions from the planning meeting live in someone's head until the minutes go out.",
    withApp: "Speak the summary right after the meeting. Clean up mode removes the ums and repeats.",
    outcome: "Minutes shared in 2 minutes, not 20.",
    mode: "Clean up",
  },
  {
    id: "translate",
    time: "12:15",
    title: "A note to the Berlin team",
    audience: "Everyone",
    bottleneck: "Writing in a second language takes twice as long and still feels stiff.",
    withApp: "Speak in English. Ground Control pastes polished German straight into Teams.",
    outcome: "Clear message, no translation tab, no copy and paste.",
    mode: "Polish + translate",
  },
  {
    id: "error",
    time: "14:00",
    title: "A stack trace nobody recognises",
    audience: "Engineering",
    bottleneck: "Copying the error into a browser chat and explaining the context again.",
    withApp: "Attach a screenshot and ask out loud. Voice explains what went wrong.",
    outcome: "Back to the fix in a minute, without leaving your desk or your editor.",
    mode: "Voice",
  },
  {
    id: "report",
    time: "15:30",
    title: "A 30-page research report",
    audience: "Leadership",
    bottleneck: "No time to read it all before the decision call at four.",
    withApp: 'Drop in the PDF and ask "What are the three biggest risks?"',
    outcome: "Hear a short spoken answer while you walk to the call.",
    mode: "Voice",
  },
  {
    id: "commit",
    time: "17:30",
    title: "Wrapping up the day",
    audience: "Engineering",
    bottleneck: "Commit messages and ticket updates written in a rush, or not at all.",
    withApp: "Describe the change out loud. Technical mode writes a tidy commit message.",
    outcome: "A readable history for the team, without the end of day drag.",
    mode: "Technical",
  },
];
