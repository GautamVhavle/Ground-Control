/**
 * Unit tests for the macOS permission checklist component.
 */

import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";

const permissions = {
  isMac: true,
  canRequest: true,
  failed: false,
  pending: null,
  status: { accessibility: true, input_monitoring: true, screen_recording: false, microphone: null } as {
    accessibility: boolean | null;
    input_monitoring: boolean | null;
    screen_recording: boolean | null;
    microphone: boolean | null;
  } | null,
  isLoading: false,
  isChecking: false,
  restartRequired: false,
  refresh: vi.fn(),
  requestPermission: vi.fn(),
  openSettings: vi.fn(),
  restartApp: vi.fn(),
};

vi.mock("@/hooks/useMacPermissions", () => ({
  useMacPermissions: () => permissions,
}));

import { MacPermissionsCard } from "@/components/settings/MacPermissionsCard";

describe("MacPermissionsCard", () => {
  beforeEach(() => {
    permissions.isMac = true;
    permissions.status = { accessibility: true, input_monitoring: true, screen_recording: false, microphone: null };
    permissions.isLoading = false;
    permissions.isChecking = false;
    permissions.restartRequired = false;
    permissions.refresh = vi.fn();
    permissions.requestPermission = vi.fn();
    permissions.openSettings = vi.fn();
    permissions.restartApp = vi.fn();
  });

  it("renders nothing on non-macOS platforms", () => {
    permissions.isMac = false;
    const { container } = render(<MacPermissionsCard />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders status for Accessibility, Screen Recording and Microphone", () => {
    render(<MacPermissionsCard />);
    expect(screen.getByText("macOS Permissions")).toBeInTheDocument();
    expect(screen.getByText(/Accessibility/)).toHaveTextContent("AccessibilityGranted");
    expect(screen.getByText(/Screen Recording/)).toHaveTextContent("Screen RecordingNot granted");
    expect(screen.getByText(/Microphone/)).toHaveTextContent("MicrophoneNot requested yet");
    expect(screen.queryByText(/Input Monitoring/)).toBeNull();
  });

  it("shows Granted and a settings link once Microphone is authorized", () => {
    permissions.status = { accessibility: true, input_monitoring: true, screen_recording: true, microphone: true };
    render(<MacPermissionsCard />);
    expect(screen.getByText(/Microphone/)).toHaveTextContent("MicrophoneGranted");
    fireEvent.click(screen.getByRole("button", { name: "Open Microphone settings in System Settings" }));
    expect(permissions.openSettings).toHaveBeenCalledWith("microphone");
  });

  it("prompts for Microphone when it has not been granted", () => {
    render(<MacPermissionsCard />);
    fireEvent.click(screen.getByRole("button", { name: "Request Microphone permission" }));
    expect(permissions.requestPermission).toHaveBeenCalledWith("microphone");
  });

  it("prompts for a missing permission instead of only opening settings", () => {
    render(<MacPermissionsCard />);
    fireEvent.click(screen.getByRole("button", { name: "Request Screen Recording permission" }));
    expect(permissions.requestPermission).toHaveBeenCalledWith("screen_recording");
    expect(permissions.openSettings).not.toHaveBeenCalled();
  });

  it("opens the matching System Settings pane for granted permissions", () => {
    permissions.status = { accessibility: true, input_monitoring: true, screen_recording: false, microphone: true };
    render(<MacPermissionsCard />);
    fireEvent.click(
      screen.getByRole("button", { name: "Open Accessibility settings in System Settings" }),
    );
    expect(permissions.openSettings).toHaveBeenCalledWith("accessibility");
  });

  it("rechecks permissions", () => {
    render(<MacPermissionsCard />);
    const button = screen.getByRole("button", { name: "Recheck macOS permissions" });
    expect(button).toBeEnabled();
    fireEvent.click(button);
    expect(permissions.refresh).toHaveBeenCalledTimes(1);
  });

  it("disables Recheck and spins while a check is in flight", () => {
    permissions.isChecking = true;
    render(<MacPermissionsCard />);
    expect(screen.getByRole("button", { name: "Recheck macOS permissions" })).toBeDisabled();
  });

  it("offers a restart when Accessibility is granted but the backend has not picked it up", () => {
    permissions.restartRequired = true;
    permissions.status = { accessibility: true, input_monitoring: true, screen_recording: true, microphone: true };
    render(<MacPermissionsCard />);
    expect(screen.getByRole("status")).toHaveTextContent("Restart Ground Control");
    fireEvent.click(screen.getByRole("button", { name: "Restart Ground Control" }));
    expect(permissions.restartApp).toHaveBeenCalledTimes(1);
  });

  it("explains missing access and hides restart until needed", () => {
    render(<MacPermissionsCard />);
    expect(screen.getByRole("status")).toHaveTextContent("Allow microphone and accessibility access");
    expect(screen.queryByRole("button", { name: "Restart Ground Control" })).toBeNull();
  });

  it("shows all required grants when enabled", () => {
    permissions.status = { accessibility: true, input_monitoring: true, screen_recording: true, microphone: true };
    render(<MacPermissionsCard />);
    expect(screen.getByRole("status")).toHaveTextContent("All permissions granted.");
    expect(screen.getByText("3 of 3 granted")).toBeInTheDocument();
  });

  it("opens Settings for a denied microphone", () => {
    permissions.status = { accessibility: true, input_monitoring: true, screen_recording: true, microphone: false };
    render(<MacPermissionsCard />);
    fireEvent.click(screen.getByRole("button", { name: "Open Microphone settings in System Settings" }));
    expect(permissions.openSettings).toHaveBeenCalledWith("microphone");
  });

  it("renders the compact onboarding variant", () => {
    render(<MacPermissionsCard compact />);
    expect(screen.getByText("macOS permissions")).toBeInTheDocument();
    expect(screen.queryByText("macOS Permissions")).toBeNull();
  });

  it("shows Checking while loading", () => {
    permissions.isLoading = true;
    permissions.status = null;
    render(<MacPermissionsCard />);
    expect(screen.getAllByText("Checking…")).toHaveLength(3);
  });
});
