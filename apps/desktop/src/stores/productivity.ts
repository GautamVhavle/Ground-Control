/**
 * Productivity stats store - tracks user's hourly rate and calculated metrics.
 * Hourly rate is stored in backend settings (general.hourly_rate).
 */

import { create } from "zustand";

const AVG_WPM = 40; // typing speed
const SPEAKING_WPM = 120; // effective speech-to-text speed (~3× faster)

interface ProductivityState {
  hourlyRate: number;
}

interface ProductivityActions {
  setHourlyRate: (rate: number) => void;
}

export type ProductivityStore = ProductivityState & ProductivityActions;

export const useProductivityStore = create<ProductivityStore>((set) => ({
  hourlyRate: 50, // default $50/hour

  setHourlyRate: (rate: number) => {
    if (rate >= 1 && rate <= 10000) {
      set({ hourlyRate: rate });
    }
  },
}));

/** Calculate productivity metrics from total words transcribed. */
export function calculateProductivityMetrics(totalWords: number, hourlyRate: number) {
  // Time calculations: assume avg_wpm is how long it would take to type those words
  const typingTimeMinutes = totalWords / AVG_WPM;
  const speakingTimeMinutes = totalWords / SPEAKING_WPM;
  const timeSavedMinutes = typingTimeMinutes - speakingTimeMinutes;
  const timeSavedHours = timeSavedMinutes / 60;
  const valueSaved = timeSavedHours * hourlyRate;

  return {
    typingTimeMinutes: Math.round(typingTimeMinutes),
    typingTimeHours: +(typingTimeMinutes / 60).toFixed(1),
    speakingTimeMinutes: Math.round(speakingTimeMinutes),
    speakingTimeHours: +(speakingTimeMinutes / 60).toFixed(1),
    timeSavedMinutes: Math.round(timeSavedMinutes),
    timeSavedHours: +(timeSavedHours).toFixed(1),
    valueSaved: Math.round(valueSaved),
  };
}

