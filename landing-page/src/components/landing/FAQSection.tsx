/**
 * FAQSection: frequently asked questions as an accessible accordion.
 */
import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown } from "lucide-react";

import { defaultTransition, fadeUp, stagger } from "../../lib/animations";
import { SectionHeader } from "../ui/SectionHeader";

interface Faq {
  q: string;
  a: string;
}

const FAQS: readonly Faq[] = [
  {
    q: "Is it free, and is it really private?",
    a: "Yes to both. Ground Control is free and open source under the MIT License. Your voice is turned into text on your own Mac, and there is no telemetry, no analytics and no account.",
  },
  {
    q: "Do I need an internet connection?",
    a: "Not after the models you use are downloaded. Dictation, local polish and voice generation can run offline, and history stays on your Mac. The app also uses the network for signed update checks, model downloads you request and any cloud AI provider you explicitly configure.",
  },
  {
    q: "Which apps does it work in?",
    a: "Any app where you can type: Outlook, Teams, Word, browsers, code editors, ticket tools. Hold the shortcut, speak, let go, and the text lands where your cursor is.",
  },
  {
    q: "Which languages are supported?",
    a: "The default English model is tuned for fast, accurate English. Switch to a Whisper model for around 99 languages. Translation into 30+ languages is available when an AI model is connected.",
  },
  {
    q: "Do I need an AI model to use it?",
    a: "Not for plain dictation. After Phonon 2.5 is downloaded, speak and release. A separate model unlocks model-backed Default and tone polish, translation, Ask AI and spoken answers. You can run that model locally with Qwen, Apple Foundation Models or llama.cpp, or choose a cloud provider.",
  },
  {
    q: "What is Ground Control Voice?",
    a: "A conversation workspace you can speak to. Hold Option+Space, ask a question, and it answers out loud with a natural voice generated on your Mac. It can look at selected text, a screenshot or a file, keeps the thread visible, accepts typed follow-ups and can be interrupted at any time.",
  },
  {
    q: "Are my screenshots stored anywhere?",
    a: "No. When you share your screen with the assistant, the screenshot is kept in memory for that request and never saved to disk. If you use a company AI endpoint, the screenshot is sent there for that answer only.",
  },
  {
    q: "What computer do I need?",
    a: "An Apple silicon Mac (M1 or newer) running macOS 12 or later, and a microphone. Phonon 2.5 runs through Apple's Metal GPU with MLX and keeps a CPU fallback. Windows support is coming soon.",
  },
  {
    q: "How do updates work?",
    a: "Ground Control checks signed GitHub Releases in the background. Restart to update verifies the release, snapshots SQLite and imported-model registrations, keeps three recent backups and replaces only the app bundle. Settings, history, models and permissions stay in their data directories.",
  },
  {
    q: "Can I find something I dictated last week?",
    a: "Yes. Every dictation is saved to a searchable history on your Mac, so you can look it up, copy it again or delete it. Nothing in your history is ever uploaded.",
  },
];

function FAQItem({ q, a, index }: { q: string; a: string; index: number }) {
  const [open, setOpen] = useState(false);
  const panelId = `faq-panel-${index}`;
  const buttonId = `faq-button-${index}`;

  return (
    <div className="border-b border-line last:border-b-0">
      <button
        id={buttonId}
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={panelId}
        className="group flex min-h-11 w-full items-center justify-between gap-6 rounded-md px-5 py-5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent sm:px-6"
      >
        <span className="flex items-baseline gap-4">
          <span className="hidden font-mono text-[11px] tracking-[0.1em] text-zinc-400 sm:inline">
            {String(index + 1).padStart(2, "0")}
          </span>
          <span className="text-[15px] font-medium text-zinc-800 transition-colors group-hover:text-ink sm:text-base">
            {q}
          </span>
        </span>
        <span
          className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border transition-colors ${
            open
              ? "border-accent/30 bg-accent-soft text-accent"
              : "border-line text-zinc-400 group-hover:border-line-strong group-hover:text-ink"
          }`}
        >
          <motion.span
            animate={{ rotate: open ? 180 : 0 }}
            transition={{ duration: 0.2 }}
            className="flex"
          >
            <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
          </motion.span>
        </span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={panelId}
            role="region"
            aria-labelledby={buttonId}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            className="overflow-hidden"
          >
            <p className="max-w-2xl px-5 pb-6 text-sm leading-relaxed text-zinc-600 sm:px-6 sm:pl-[3.75rem]">
              {a}
            </p>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/** Questions people ask most, answered in plain language. */
export function FAQSection() {
  return (
    <section id="faq" className="px-6 py-20 sm:py-24">
      <div className="mx-auto max-w-3xl">
        <SectionHeader
          index="05"
          label="FAQ"
          title="Questions, answered."
          subtitle="The short answers people ask for most."
        />

        <motion.div
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true, margin: "-50px" }}
          variants={stagger}
          className="overflow-hidden rounded-2xl border border-line bg-card shadow-[0_1px_2px_rgba(17,17,19,0.04)]"
        >
          {FAQS.map((faq, index) => (
            <motion.div key={faq.q} variants={fadeUp} transition={defaultTransition}>
              <FAQItem q={faq.q} a={faq.a} index={index} />
            </motion.div>
          ))}
        </motion.div>
      </div>
    </section>
  );
}
