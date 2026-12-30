/** Explicit warning before using a local general LLM for Ask AI or Voice Agent. */

import { AlertTriangle } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface LocalLlmConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
  feature: "Ask AI" | "Voice Agent";
}

/** Warns that a local general model is less capable before each assisted request. */
export function LocalLlmConfirmDialog({
  open,
  onOpenChange,
  onConfirm,
  feature,
}: LocalLlmConfirmDialogProps): React.JSX.Element {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-300" aria-hidden />
            Continue with a local model?
          </DialogTitle>
          <DialogDescription className="leading-6">
            Local models are private and free, but they are less capable than cloud models and can be slower or
            produce incorrect answers on complex questions. Ground Control recommends local models for polishing
            and lightweight tasks. Only continue with {feature} if you are comfortable with those limits.
          </DialogDescription>
        </DialogHeader>
        <div className="rounded-xl border border-amber-400/15 bg-amber-400/[0.06] px-3 py-2.5 text-xs leading-5 text-amber-100/80">
          For reliable answers, choose a cloud provider in AI Providers. Nothing is sent anywhere when you cancel.
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            onClick={() => {
              onOpenChange(false);
              onConfirm();
            }}
          >
            Continue anyway
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
