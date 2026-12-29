/** Regression coverage for non-layout-shifting toast notifications. */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { NotificationContainer } from "@/components/notifications/NotificationContainer";
import { notify, useNotificationsStore } from "@/stores/notifications";

describe("NotificationContainer", () => {
  beforeEach(() => useNotificationsStore.setState({ notifications: [] }));

  it("anchors toasts in a fixed overlay rather than a shell flex child", () => {
    render(<NotificationContainer />);
    const container = screen.getByLabelText("Notifications");
    expect(container).toHaveClass("fixed", "left-1/2", "pointer-events-none");
    // A broad `.glass-shell > *` positioning rule previously overrode `fixed`, making the
    // notification a third flex child and shifting the entire window to the right.
    const css = readFileSync(resolve(__dirname, "../../styles/globals.css"), "utf8");
    expect(css).not.toContain(".glass-shell > *");
  });

  it("renders a compact message with an accessible alert role", () => {
    notify.info("Copied", "Transcript copied to clipboard");
    render(<NotificationContainer />);
    expect(screen.getByRole("alert")).toHaveTextContent("Copied");
    expect(screen.getByRole("button", { name: "Dismiss notification" })).toBeInTheDocument();
  });
});
