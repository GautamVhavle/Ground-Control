import type { Config } from "tailwindcss";
import tailwindcssAnimate from "tailwindcss-animate";

const config: Config = {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        background: "#0B0C0F",
        surface: "#17181D",
        accent: {
          DEFAULT: "#0A84FF",
          foreground: "#FFFFFF",
        },
        border: "#2C2C31",
        foreground: "#F5F5F7",
        muted: {
          DEFAULT: "#1F2026",
          foreground: "#98989F",
        },
        destructive: {
          DEFAULT: "#FF453A",
          foreground: "#1A0605",
        },
        card: {
          DEFAULT: "#17181D",
          foreground: "#F5F5F7",
        },
        popover: {
          DEFAULT: "#1C1D22",
          foreground: "#F5F5F7",
        },
        primary: {
          DEFAULT: "#0A84FF",
          foreground: "#FFFFFF",
        },
        secondary: {
          DEFAULT: "#2C2C31",
          foreground: "#F5F5F7",
        },
        ring: "#0A84FF",
        input: "#3A3A3F",
        /** Ground Control Voice Agent aurora palette (accent blue → violet → cyan). */
        agent: {
          violet: "#8B5CF6",
          cyan: "#22D3EE",
          rose: "#FB7185",
          mint: "#34D399",
          amber: "#FBBF24",
          ink: "#0B0A16",
        },
      },
      backgroundImage: {
        /** Full aurora loop used for the rotating Voice Agent hero border. */
        "agent-conic": "conic-gradient(from 0deg, #3B82F6, #8B5CF6, #22D3EE, #3B82F6)",
        /** Fading arc used by the "thinking" orb shimmer. */
        "agent-arc":
          "conic-gradient(from 0deg, rgba(59,130,246,0) 0deg, #3B82F6 120deg, #8B5CF6 210deg, #22D3EE 290deg, rgba(34,211,238,0) 330deg)",
        /** Specular highlight on the orb core. */
        "agent-shine":
          "radial-gradient(circle at 32% 26%, rgba(250,250,250,0.6), rgba(250,250,250,0) 55%)",
        /** Soft multi-point glow behind Voice Agent surfaces. */
        "agent-aurora":
          "radial-gradient(55% 90% at 0% 0%, rgba(139,92,246,0.20), rgba(139,92,246,0) 60%), radial-gradient(45% 80% at 100% 100%, rgba(34,211,238,0.12), rgba(34,211,238,0) 60%), radial-gradient(40% 70% at 65% 0%, rgba(59,130,246,0.14), rgba(59,130,246,0) 60%)",
        /** Dot-grid texture. */
        "agent-dots": "radial-gradient(rgba(250,250,250,0.07) 1px, rgba(250,250,250,0) 1px)",
        /** Dark lower-right shading that gives the orb core volume. */
        "agent-depth":
          "radial-gradient(circle at 72% 86%, rgba(11,10,22,0.6), rgba(11,10,22,0) 62%)",
        /** Coloured light bleeding in from the lower-left of the orb core. */
        "agent-bounce":
          "radial-gradient(circle at 22% 90%, rgba(34,211,238,0.45), rgba(34,211,238,0) 50%)",
        /** Faint conic sweep for the slowly rotating orb stage ring. */
        "agent-sweep":
          "conic-gradient(from 0deg, rgba(59,130,246,0), rgba(139,92,246,0.55) 25%, rgba(34,211,238,0.45) 50%, rgba(59,130,246,0) 75%)",
      },
      boxShadow: {
        /** Glassy rim + soft drop shadow for the orb core. */
        "agent-orb":
          "inset 0 1px 1px rgba(250,250,250,0.35), inset 0 -10px 22px rgba(11,10,22,0.5), 0 10px 30px rgba(11,10,22,0.55)",
        /** Soft violet glow for an active Voice Agent surface. */
        "agent-glow": "0 0 48px rgba(139,92,246,0.22)",
        /** Keycap: a hard bottom edge makes a <kbd> read as a key. */
        keycap: "0 2px 0 rgba(0,0,0,0.55), inset 0 1px 0 rgba(250,250,250,0.08)",
      },
      backgroundSize: {
        dots: "18px 18px",
      },
      borderRadius: {
        lg: "0.75rem",
        md: "0.5rem",
        sm: "0.25rem",
      },
      fontFamily: {
        sans: ["-apple-system", "BlinkMacSystemFont", "SF Pro Text", "SF Pro Display", "Helvetica Neue", "sans-serif"],
        mono: ["SFMono-Regular", "Menlo", "monospace"],
        pixel: ["SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [tailwindcssAnimate],
};

export default config;
