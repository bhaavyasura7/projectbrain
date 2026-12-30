import { useEffect, useRef, useState } from "react";

type Recognition = {
  processLocally: boolean;
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  start(): void;
  stop(): void;
  abort(): void;
  onend: () => void;
  onerror: (e: { error: string }) => void;
  onresult: (e: {
    resultIndex: number;
    results: SpeechRecognitionResultList;
  }) => void;
};
type Engine = {
  new (): Recognition;
  available?(options: {
    langs: string[];
    processLocally: true;
  }): Promise<string>;
};

export function LocalDictation({
  receive,
}: {
  receive: (text: string) => void;
}) {
  const [consent, allow] = useState(false);
  const [lang, language] = useState("en-US");
  const [active, mark] = useState(false);
  const [note, report] = useState("");
  const [draft, edit] = useState("");
  const current = useRef<Recognition | null>(null);
  useEffect(
    () => () => {
      const engine = current.current;
      current.current = null;
      engine?.abort();
    },
    [],
  );

  async function begin() {
    if (!consent || current.current) return;
    const browser = window as Window & {
      SpeechRecognition?: Engine;
      webkitSpeechRecognition?: Engine;
    };
    const Engine = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
    const unavailable =
      "Local recognition is unavailable for this browser or language. Use meeting captions or import a transcript.";
    if (!Engine?.available) return report(unavailable);
    const engine = new Engine();
    if (!("processLocally" in engine)) return report(unavailable);
    current.current = engine;
    mark(true);
    report("Checking on-device language support…");
    const finish = (message: string) => {
      if (current.current !== engine) return;
      current.current = null;
      mark(false);
      report(message);
    };
    try {
      const status = await Engine.available({
        langs: [lang],
        processLocally: true,
      });
      if (current.current !== engine) return;
      if (status !== "available") return finish(unavailable);
      engine.processLocally = true;
      if (!engine.processLocally) return finish(unavailable);
      engine.continuous = true;
      engine.interimResults = false;
      engine.lang = lang;
      engine.onresult = (e) => {
        if (current.current !== engine) return;
        const lines: string[] = [];
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const result = e.results[i];
          const text = result[0]?.transcript.trim();
          if (result.isFinal && text) lines.push("Unknown: " + text);
        }
        if (lines.length)
          edit((previous) => [previous, ...lines].filter(Boolean).join("\n"));
      };
      engine.onend = () =>
        finish("Microphone stopped. Check speaker labels before saving.");
      engine.onerror = (e) =>
        finish(
          e.error === "not-allowed"
            ? "Microphone permission denied."
            : "Dictation stopped · " + e.error,
        );
      engine.start();
      report("Listening on this device…");
    } catch {
      finish(unavailable);
    }
  }
  return (
    <section className="subcard">
      <strong>On-device microphone</strong>
      <p>
        For in-room speech. For meeting tab audio, use the caption extension.
        Closing this form stops listening.
      </p>
      <label>
        Spoken language
        <select
          value={lang}
          disabled={active}
          onChange={(e) => language(e.target.value)}
        >
          {["en-US", "en-IN", "hi-IN", "te-IN", "ta-IN", "kn-IN"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </label>
      <label>
        <input
          type="checkbox"
          checked={consent}
          disabled={active}
          onChange={(e) => allow(e.target.checked)}
        />
        Everyone present agreed to on-device transcription.
      </label>
      {active ? (
        <button
          type="button"
          onClick={() => {
            const engine = current.current;
            if (!engine) return;
            if (note.startsWith("Checking")) {
              current.current = null;
              mark(false);
              report("Cancelled");
            } else engine.stop();
          }}
        >
          Stop listening
        </button>
      ) : (
        <button type="button" disabled={!consent} onClick={begin}>
          Start listening
        </button>
      )}
      <p role="status">{note}</p>
      {draft && (
        <>
          <blockquote style={{ whiteSpace: "pre-wrap" }}>{draft}</blockquote>
          <button
            type="button"
            disabled={active}
            onClick={() => receive(draft)}
          >
            Use transcript
          </button>
          <button type="button" disabled={active} onClick={() => edit("")}>
            Discard draft
          </button>
        </>
      )}
    </section>
  );
}
