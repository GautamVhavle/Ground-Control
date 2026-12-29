/**
 * Error boundary for page-level components, including failed lazy chunk loads.
 */

import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

/** Props for {@link PageErrorBoundary}. */
interface PageErrorBoundaryProps {
  /** Changing this value (e.g. the current page id) clears a previous error. */
  resetKey: string;
  /** Called before the boundary resets on "Try again", e.g. to drop a failed lazy import. */
  onRetry?: () => void;
  children: ReactNode;
}

interface PageErrorBoundaryState {
  hasError: boolean;
}

/** Shows a friendly message with a retry action when a page throws while rendering or loading. */
export class PageErrorBoundary extends Component<PageErrorBoundaryProps, PageErrorBoundaryState> {
  state: PageErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): PageErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    if (import.meta.env.DEV) {
      console.error("Page failed to render", error, info.componentStack);
    }
  }

  componentDidUpdate(prevProps: PageErrorBoundaryProps): void {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false });
    }
  }

  private handleRetry = (): void => {
    this.props.onRetry?.();
    this.setState({ hasError: false });
  };

  render(): ReactNode {
    if (!this.state.hasError) return this.props.children;
    return (
      <div
        role="alert"
        className="flex h-full flex-col items-center justify-center gap-3 text-center"
      >
        <h2 className="text-lg font-semibold text-foreground">This page couldn&apos;t be shown</h2>
        <p className="max-w-sm text-sm text-muted-foreground">
          Something went wrong while loading this page. Please try again.
        </p>
        <Button type="button" onClick={this.handleRetry} className="min-h-11 min-w-11">
          Try again
        </Button>
      </div>
    );
  }
}
