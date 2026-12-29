/**
 * Audio page - microphone selection, gain, VAD meter, noise suppression,
 * whisper mode, and microphone test.
 */

import { useState, useCallback, useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Mic, RefreshCw, EarOff, Play, Square, Volume2, Trash2 } from "lucide-react";

import { VadMeter } from "@/components/audio/VadMeter";
import { isWindowsPlatform } from "@/lib/platform";

import {
  fetchAudioDevices,
  fetchAudioOutputDevices,
  fetchSettings,
  patchSettings,
  startMicTest,
  stopMicTest,
  fetchMicTestAudio,
  discardMicTestAudio,
} from "@/services/http";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Spinner } from "@/components/ui/spinner";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useConnectionStore } from "@/stores/connection";
import { useRecordingStore } from "@/stores/recording";
import { notify } from "@/stores/notifications";

const SAMPLE_RATES = [8000, 16000, 22050, 44100, 48000];

/** Audio configuration page with real-time VAD meter. */
export function Audio() {
  const backendUrl = useConnectionStore((s) => s.backendUrl);
  const isRecording = useRecordingStore((s) => s.isRecording);
  const queryClient = useQueryClient();
  const [gainValue, setGainValue] = useState(1.0);
  const gainDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Mic test state
  const [isMicTesting, setIsMicTesting] = useState(false);
  const [hasTestAudio, setHasTestAudio] = useState(false);
  const [isPlayingTest, setIsPlayingTest] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const {
    data: devicesResponse,
    isLoading: devicesLoading,
    refetch: refetchDevices,
  } = useQuery({
    queryKey: ["audio-devices", backendUrl],
    queryFn: () => fetchAudioDevices(backendUrl),
  });

  const {
    data: outputDevicesResponse,
    isLoading: outputDevicesLoading,
    refetch: refetchOutputDevices,
  } = useQuery({
    queryKey: ["audio-output-devices", backendUrl],
    queryFn: () => fetchAudioOutputDevices(backendUrl),
  });

  const { data: settings, isLoading: settingsLoading } = useQuery({
    queryKey: ["settings", backendUrl],
    queryFn: () => fetchSettings(backendUrl),
  });

  useEffect(() => {
    if (settings?.audio.gain !== undefined) {
      setGainValue(settings.audio.gain);
    }
  }, [settings?.audio.gain]);

  const patchMutation = useMutation({
    mutationFn: (patch: Parameters<typeof patchSettings>[0]) => patchSettings(patch, backendUrl),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["settings"] }),
    onError: (err: Error) => notify.error("Failed to save audio setting", err.message),
  });

  const handleDeviceChange = useCallback(
    (deviceId: string) => {
      patchMutation.mutate({ audio: { device_id: deviceId === "__default__" ? null : deviceId } });
    },
    [patchMutation],
  );

  const handleOutputDeviceChange = useCallback(
    (deviceId: string) => {
      patchMutation.mutate({
        audio: { output_device_id: deviceId === "__default__" ? null : deviceId },
      });
    },
    [patchMutation],
  );

  const handleSampleRateChange = useCallback(
    (rate: string) => {
      patchMutation.mutate({ audio: { sample_rate: parseInt(rate, 10) } });
    },
    [patchMutation],
  );

  const handleNoiseSuppressionChange = useCallback(
    (enabled: boolean) => {
      patchMutation.mutate({ audio: { noise_suppression: enabled } });
    },
    [patchMutation],
  );

  const handleWhisperModeChange = useCallback(
    (enabled: boolean) => {
      patchMutation.mutate({ audio: { whisper_mode: enabled } });
    },
    [patchMutation],
  );

  const handleGainChange = useCallback(
    (value: number) => {
      setGainValue(value);
      if (gainDebounceRef.current) clearTimeout(gainDebounceRef.current);
      gainDebounceRef.current = setTimeout(() => {
        patchMutation.mutate({ audio: { gain: value } });
      }, 400);
    },
    [patchMutation],
  );

  const handleStartMicTest = useCallback(async () => {
    try {
      await startMicTest(backendUrl);
      setIsMicTesting(true);
      setHasTestAudio(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to start mic test";
      notify.error("Mic test error", message);
    }
  }, [backendUrl]);

  const handleStopMicTest = useCallback(async () => {
    try {
      await stopMicTest(backendUrl);
      setIsMicTesting(false);
      setHasTestAudio(true);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to stop mic test";
      notify.error("Mic test error", message);
    }
  }, [backendUrl]);

  const handlePlayTestAudio = useCallback(async () => {
    try {
      const response = await fetchMicTestAudio(backendUrl);
      const audioSrc = `data:audio/wav;base64,${response.audio_base64}`;
      if (audioRef.current) {
        audioRef.current.pause();
      }
      const audio = new window.Audio(audioSrc);
      audioRef.current = audio;
      setIsPlayingTest(true);
      audio.onended = () => setIsPlayingTest(false);
      audio.onerror = () => {
        setIsPlayingTest(false);
        notify.error("Playback error", "Failed to play mic test audio");
      };

      // Route playback to the selected output device via setSinkId when a
      // specific output device is chosen (not the system default).
      // PortAudio device names and browser media labels often differ slightly,
      // so we try a progressively looser substring match.
      const selectedOutputId = settings?.audio.output_device_id ?? null;
      if (selectedOutputId !== null && "setSinkId" in audio) {
        const allOutputDevices = outputDevicesResponse?.devices ?? [];
        const selectedDevice = allOutputDevices.find((d) => d.id === selectedOutputId);
        if (selectedDevice) {
          try {
            const mediaDevices = await navigator.mediaDevices.enumerateDevices();
            const outputDevices = mediaDevices.filter((md) => md.kind === "audiooutput");

            // Build candidate keywords from the PortAudio device name.
            // e.g. "Headphones (AirPods Pro)" → ["headphones", "airpods pro", "airpods"]
            const deviceNameLower = selectedDevice.name.toLowerCase();
            const parenContent = /\(([^)]+)\)/g;
            const keywords: string[] = [deviceNameLower];
            let parenMatch = parenContent.exec(deviceNameLower);
            while (parenMatch) {
              parenMatch = parenContent.exec(deviceNameLower);
              if (!parenMatch) break;
              const group = parenMatch[1];
              if (group !== undefined) {
                keywords.push(group.trim());
                // Also try first word of paren content for short model names
                const firstWord = group.trim().split(/\s+/)[0];
                if (firstWord !== undefined) keywords.push(firstWord);
              }
            }

            const match = outputDevices.find((md) => {
              if (!md.label) return false; // empty labels = no permission yet
              const label = md.label.toLowerCase();
              return keywords.some((kw) => kw.length > 3 && label.includes(kw));
            });

            if (match?.deviceId) {
              await (
                audio as HTMLAudioElement & { setSinkId: (id: string) => Promise<void> }
              ).setSinkId(match.deviceId);
            }
          } catch {
            // setSinkId failure is non-fatal - fall back to default output
          }
        }
      }

      await audio.play();
    } catch (err) {
      setIsPlayingTest(false);
      const message = err instanceof Error ? err.message : "Failed to play test audio";
      notify.error("Playback error", message);
    }
  }, [backendUrl, outputDevicesResponse, settings?.audio.output_device_id]);

  const handleDiscardTestAudio = useCallback(async () => {
    try {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      setIsPlayingTest(false);
      await discardMicTestAudio(backendUrl);
      setHasTestAudio(false);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to discard test audio";
      notify.error("Discard error", message);
    }
  }, [backendUrl]);

  // Clean up audio on unmount
  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
    };
  }, []);

  const isLoading = devicesLoading || outputDevicesLoading || settingsLoading;
  const devices = devicesResponse?.devices ?? [];
  const outputDevices = outputDevicesResponse?.devices ?? [];
  const currentDeviceId = settings?.audio.device_id ?? "__default__";
  const currentOutputDeviceId = settings?.audio.output_device_id ?? "__default__";

  const handleRefreshDevices = useCallback(() => {
    void refetchDevices();
    void refetchOutputDevices();
  }, [refetchDevices, refetchOutputDevices]);

  return (
    <div className="mx-auto flex w-full max-w-[780px] flex-col gap-5 py-4">
      <div>
        <h1 className="text-[22px] font-semibold tracking-[-0.025em] text-foreground">Audio &amp; Mic</h1>
        <p className="mt-0.5 text-[13px] text-muted-foreground">
          Choose an input, tune its level and run a quick microphone test.
        </p>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-3 py-8">
          <Spinner size={20} />
          <p className="text-sm text-muted-foreground">Loading audio settings…</p>
        </div>
      ) : (
        <div className="grid gap-4">
          {/* Device selection - mic + speaker in one row */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle>Audio Devices</CardTitle>
                  <CardDescription>
                    Select your microphone and speaker. For Bluetooth headsets (e.g.&nbsp;AirPods),
                    pick the same device for both to activate the correct audio profile.
                  </CardDescription>
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={handleRefreshDevices}
                  aria-label="Refresh device list"
                >
                  <RefreshCw className="h-4 w-4" />
                </Button>
              </div>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="grid grid-cols-2 gap-4">
                {/* Microphone */}
                <div className="flex flex-col gap-2">
                  <Label className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                    <Mic className="h-3.5 w-3.5 text-accent" />
                    Microphone
                  </Label>
                  <Select value={currentDeviceId} onValueChange={handleDeviceChange}>
                    <SelectTrigger aria-label="Select microphone">
                      <SelectValue placeholder="Select mic…" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="__default__">System default</SelectItem>
                      {devices.map((d) => (
                        <SelectItem key={d.id} value={d.id}>
                          {d.name}
                          {d.is_default ? " (default)" : ""}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {devices.length === 0 && (
                    <p className="text-xs text-muted-foreground">No input devices detected</p>
                  )}
                </div>

                {/* Speaker */}
                <div className="flex flex-col gap-2">
                  <Label className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                    <Volume2 className="h-3.5 w-3.5 text-accent" />
                    Speaker
                  </Label>
                  <Select value={currentOutputDeviceId} onValueChange={handleOutputDeviceChange}>
                    <SelectTrigger aria-label="Select speaker">
                      <SelectValue placeholder="Select speaker…" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="__default__">System default</SelectItem>
                      {outputDevices.map((d) => (
                        <SelectItem key={d.id} value={d.id}>
                          {d.name}
                          {d.is_default ? " (default)" : ""}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {outputDevices.length === 0 && (
                    <p className="text-xs text-muted-foreground">No output devices detected</p>
                  )}
                </div>
              </div>

              {/* Warn when the selected mic is a Bluetooth device - unreliable on Windows */}
              {(() => {
                const selectedMic = devices.find((d) => d.id === currentDeviceId);
                // WASAPI shared-mode Bluetooth issues are Windows-specific; Core Audio handles them.
                const isBluetooth =
                  isWindowsPlatform() &&
                  selectedMic !== undefined &&
                  (/airpod|bluetooth|headset/i.test(selectedMic.name) ||
                    selectedMic.host_api !== "Windows WASAPI");
                return isBluetooth ? (
                  <div className="flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                    <span className="mt-0.5 shrink-0">⚠</span>
                    <span>
                      Bluetooth microphones are not reliably supported on Windows. Recording may
                      fail or produce no audio. Use a wired USB or 3.5&nbsp;mm microphone for
                      reliable transcription.
                    </span>
                  </div>
                ) : null;
              })()}
            </CardContent>
          </Card>

          {/* VAD meter */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Voice Activity</CardTitle>
              <CardDescription>Real-time voice detection level</CardDescription>
            </CardHeader>
            <CardContent>
              <VadMeter label="Voice activity level" isMicTesting={isMicTesting} />
              {!isMicTesting && !isRecording && (
                <p className="mt-2 text-xs text-muted-foreground">
                  Use the Microphone Test below to see live voice activity
                </p>
              )}
            </CardContent>
          </Card>

          {/* Gain slider */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Microphone Gain</CardTitle>
              <CardDescription>Adjust input amplification (1.0 = no change)</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <div className="flex items-center gap-4">
                <input
                  type="range"
                  min={0.1}
                  max={4.0}
                  step={0.05}
                  value={gainValue}
                  onChange={(e) => handleGainChange(parseFloat(e.currentTarget.value))}
                  className="flex-1 accent-accent"
                  aria-label="Microphone gain"
                />
                <Badge variant="secondary" className="w-12 justify-center font-mono">
                  {gainValue.toFixed(2)}
                </Badge>
              </div>
            </CardContent>
          </Card>

          {/* Sample rate */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Sample Rate</CardTitle>
              <CardDescription>Audio capture sample rate in Hz</CardDescription>
            </CardHeader>
            <CardContent>
              <Select
                value={String(settings?.audio.sample_rate ?? 16000)}
                onValueChange={handleSampleRateChange}
              >
                <SelectTrigger aria-label="Select sample rate">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {SAMPLE_RATES.map((r) => (
                    <SelectItem key={r} value={String(r)}>
                      {r >= 1000 ? `${r / 1000} kHz` : `${r} Hz`}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </CardContent>
          </Card>

          {/* Noise suppression */}
          <Card>
            <CardContent className="flex items-center justify-between py-5">
              <div>
                <Label className="text-sm font-medium text-foreground">Noise Suppression</Label>
                <p className="text-xs text-muted-foreground">
                  Apply RNNoise noise reduction before transcription
                </p>
              </div>
              <Switch
                checked={settings?.audio.noise_suppression ?? false}
                onCheckedChange={handleNoiseSuppressionChange}
                disabled={patchMutation.isPending}
                aria-label="Enable noise suppression"
              />
            </CardContent>
          </Card>

          {/* Whisper Mode */}
          <Card>
            <CardContent className="flex items-center justify-between py-5">
              <div className="flex items-center gap-3">
                <EarOff className="h-5 w-5 text-accent" />
                <div>
                  <div className="flex items-center gap-2">
                    <Label className="text-sm font-medium text-foreground">Whisper Mode</Label>
                    <Badge variant="outline" className="px-1.5 py-0 text-xs">
                      beta
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Boost microphone sensitivity for whispered or quiet speech. Increases gain and
                    lowers VAD threshold automatically.
                  </p>
                </div>
              </div>
              <Switch
                checked={settings?.audio.whisper_mode ?? false}
                onCheckedChange={handleWhisperModeChange}
                disabled={patchMutation.isPending}
                aria-label="Toggle whisper mode"
              />
            </CardContent>
          </Card>

          {/* Microphone Test */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <Mic className="h-4 w-4 text-accent" />
                Microphone Test
              </CardTitle>
              <CardDescription>
                Test your microphone and hear your own voice. Audio is temporary and not stored.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {/* Test controls */}
              <div className="flex items-center gap-3">
                {!isMicTesting ? (
                  <Button
                    size="sm"
                    onClick={() => void handleStartMicTest()}
                    disabled={isRecording}
                    aria-label="Start microphone test"
                  >
                    <Play className="mr-1.5 h-4 w-4" />
                    Start Test
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => void handleStopMicTest()}
                    aria-label="Stop microphone test"
                  >
                    <Square className="mr-1.5 h-4 w-4" />
                    Stop Test
                  </Button>
                )}
                {isRecording && !isMicTesting && (
                  <p className="text-xs text-muted-foreground">
                    Cannot test while recording is active
                  </p>
                )}
              </div>

              {/* Live VAD meter during test */}
              {isMicTesting && (
                <div>
                  <p className="mb-1.5 text-xs font-medium text-muted-foreground">
                    Live Voice Activity
                  </p>
                  <VadMeter label="Mic test voice activity level" labelSpacing="compact" />
                </div>
              )}

              {/* Playback controls after test */}
              {hasTestAudio && !isMicTesting && (
                <div className="flex items-center gap-3 rounded-lg border border-border bg-background p-3">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void handlePlayTestAudio()}
                    disabled={isPlayingTest}
                    aria-label={isPlayingTest ? "Playing test audio" : "Play test audio"}
                  >
                    {isPlayingTest ? <Spinner size={14} /> : <Volume2 className="mr-1.5 h-4 w-4" />}
                    {isPlayingTest ? "Playing…" : "Listen"}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => void handleDiscardTestAudio()}
                    aria-label="Discard test audio"
                  >
                    <Trash2 className="mr-1.5 h-4 w-4" />
                    Discard
                  </Button>
                  <p className="text-xs text-muted-foreground">
                    Listen to your recorded test audio
                  </p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

