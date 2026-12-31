import { Keycap } from "../demo/Keycap";
import { VoiceBars } from "../demo/VoiceBars";
import { HERO_EXAMPLE } from "./landingContent";

function splitWord(text: string, word: string) {
  const index = text.indexOf(word);
  if (index < 0) return { before: text, match: "", after: "" };
  return {
    before: text.slice(0, index),
    match: word,
    after: text.slice(index + word.length),
  };
}

/** A complete, readable dictation example. Motion is layered on only after this renders. */
export function HeroExample() {
  const { spoken, result, changedWord } = HERO_EXAMPLE;
  const phraseStart = spoken.indexOf("Thursday");
  const phraseEnd = spoken.indexOf(changedWord) + changedWord.length;
  const spokenBefore = phraseStart >= 0 ? spoken.slice(0, phraseStart) : "";
  const spokenPhrase =
    phraseStart >= 0 && phraseEnd > phraseStart
      ? spoken.slice(phraseStart, phraseEnd)
      : spoken;
  const spokenAfter =
    phraseStart >= 0 && phraseEnd > phraseStart ? spoken.slice(phraseEnd) : "";
  const phraseParts = splitWord(spokenPhrase, changedWord);
  const resultParts = splitWord(result, changedWord);

  return (
    <div className="gc-hero-example">
      <figure className="gc-hero-figure" data-hero-example>
        <div className="gc-hero-stage">
          <div className="gc-hero-audio">
            <div className="gc-hero-audio-head">
              <span>You say</span>
              <span className="gc-hero-hold">
                <span>Hold</span>
                <span className="gc-hero-key" data-hero-key>
                  <Keycap keys={["Option"]} size="sm" tone="dark" />
                </span>
              </span>
              <span className="gc-hero-bars" data-hero-bars>
                <VoiceBars mode="idle" size={44} />
              </span>
            </div>
            <p className="gc-hero-spoken">
              {spokenBefore}
              <span className="gc-hero-heard" data-hero-heard>
                {phraseParts.before}
                {phraseParts.match && (
                  <span className="gc-hero-spoken-word" data-hero-spoken-friday>
                    {phraseParts.match}
                  </span>
                )}
                {phraseParts.after}
              </span>
              {spokenAfter}
            </p>
          </div>

          <div className="gc-hero-trace" aria-hidden="true">
            <span data-hero-trace />
          </div>

          <div className="gc-hero-reply">
            <p className="gc-hero-reply-label">Reply · Project review</p>
            <p className="gc-hero-result">
              {resultParts.before}
              {resultParts.match && (
                <span className="gc-hero-changed" data-hero-result-friday>
                  {resultParts.match}
                </span>
              )}
              {resultParts.after}
              <span className="gc-hero-caret" data-hero-caret aria-hidden="true" />
            </p>
          </div>
        </div>
        <figcaption>Mac app example · Local polish</figcaption>
      </figure>
      <p className="gc-hero-explanation">
        With local polish on, an AI model on your Mac keeps the day you meant.
      </p>
    </div>
  );
}
