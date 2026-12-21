import React, { useCallback, useEffect, useRef, useState } from 'react';
import { endSession, sendFrame, startSession } from './api';

const FRAME_MS = 100; // must match SAMPLE_FPS in the backend
const MIN_FPS = 5;
const SKELETON = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24],
  [23, 24], [23, 25], [25, 27], [24, 26], [26, 28],
];

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function drawPose(canvas, video, pose) {
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  if (!pose) return;
  const ctx = canvas.getContext('2d');
  const h = canvas.height; // landmark units are image heights on both axes
  ctx.strokeStyle = '#2dd4bf';
  ctx.lineWidth = Math.max(3, h / 160);
  ctx.lineCap = 'round';
  for (const [a, b] of SKELETON) {
    if (pose[a][2] < 0.5 || pose[b][2] < 0.5) continue;
    ctx.beginPath();
    ctx.moveTo(pose[a][0] * h, pose[a][1] * h);
    ctx.lineTo(pose[b][0] * h, pose[b][1] * h);
    ctx.stroke();
  }
}

function beep() {
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) return;
  const ctx = new Audio();
  const tone = ctx.createOscillator();
  const gain = ctx.createGain();
  gain.gain.value = 0.2;
  tone.frequency.value = 880;
  tone.connect(gain).connect(ctx.destination);
  tone.start();
  tone.stop(ctx.currentTime + 0.8);
  tone.onended = () => ctx.close();
}

function cameraMessage(error) {
  if (error.name === 'NotAllowedError') return 'Camera access was blocked. Allow it in your browser settings and try again.';
  if (error.name === 'NotFoundError') return 'No camera was found on this device.';
  return `Could not start the camera: ${error.message}`;
}

export default function LiveMonitor({ onIncident }) {
  const videoRef = useRef(null);
  const overlayRef = useRef(null);
  const runRef = useRef(null); // the active run; replaced or cleared to stop its loop
  const [running, setRunning] = useState(false);
  const [reading, setReading] = useState(null);
  const [fps, setFps] = useState(null);
  const [error, setError] = useState(null);
  const [alarm, setAlarm] = useState(null);

  const stop = useCallback(() => {
    const run = runRef.current;
    runRef.current = null;
    run?.stream?.getTracks().forEach((track) => track.stop());
    if (run?.session) endSession(run.session).catch(() => {});
    setRunning(false);
    setReading(null);
    setFps(null);
  }, []);

  useEffect(() => stop, [stop]);

  async function start() {
    const run = { stream: null, session: null };
    runRef.current = run;
    const active = () => runRef.current === run;
    setError(null);
    setAlarm(null);
    setRunning(true);

    try {
      if (!navigator.mediaDevices) throw new Error('camera access needs localhost or HTTPS.');
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 } },
      });
      if (!active()) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      run.stream = stream;
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
    } catch (err) {
      if (active()) {
        stop();
        setError(cameraMessage(err));
      }
      return;
    }

    const video = videoRef.current;
    const canvas = document.createElement('canvas');
    const scale = Math.min(1, 640 / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const began = performance.now();
    let sent = [];

    while (active()) {
      const tick = performance.now();
      try {
        if (!run.session) {
          const { id } = await startSession();
          if (!active()) {
            endSession(id).catch(() => {});
            return;
          }
          run.session = id;
        }
        const t = (performance.now() - began) / 1000;
        canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.8));
        const result = await sendFrame(run.session, t, blob);
        if (!active()) return;

        setError(null);
        setReading(result);
        drawPose(overlayRef.current, video, result.pose);
        sent = [...sent, t].filter((s) => t - s < 3);
        if (sent.length > 5) setFps((sent.length - 1) / (t - sent[0]));
        if (result.alarm) {
          setAlarm(new Date());
          beep();
          onIncident();
        }
      } catch (err) {
        if (!active()) return;
        if (err.status === 404) run.session = null; // expired, e.g. after a server restart
        setReading(null);
        setError(`Monitoring interrupted, retrying. ${err.message}`);
        await wait(1500);
      }
      await wait(Math.max(0, FRAME_MS - (performance.now() - tick)));
    }
  }

  let status = 'Camera off';
  if (running) {
    if (!reading) status = 'Connecting…';
    else if (!reading.person) status = 'No person in view';
    else if (reading.probability === null) status = 'Person found, warming up';
    else status = 'Monitoring';
  }

  return (
    <section className="card">
      {alarm && (
        <div role="alert" className="mb-4 flex items-center justify-between gap-4 rounded-md bg-red-700 px-4 py-3 text-white">
          <p><strong>⚠ Possible fall detected</strong> at {alarm.toLocaleTimeString()}. Check on the person now.</p>
          <button className="rounded border border-white/60 px-3 py-1 text-sm hover:bg-white/10" onClick={() => setAlarm(null)}>Dismiss</button>
        </div>
      )}
      <div className="relative aspect-[4/3] overflow-hidden rounded-md bg-stone-900">
        <video ref={videoRef} muted playsInline className="absolute inset-0 h-full w-full object-contain" />
        <canvas ref={overlayRef} className={`absolute inset-0 h-full w-full object-contain ${running ? '' : 'hidden'}`} />
        {!running && (
          <p className="absolute inset-0 grid place-items-center bg-stone-900 px-6 text-center text-sm text-stone-300">
            Place the camera at about chest height with the whole body and the floor in view.
          </p>
        )}
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-medium">{status}</p>
          <p className="text-sm tabular-nums text-stone-600">
            {reading?.probability != null && `Fall probability ${Math.round(reading.probability * 100)}%`}
            {reading?.probability != null && fps && ' · '}
            {fps && `${fps.toFixed(1)} frames/s`}
          </p>
        </div>
        <button className={running ? 'btn' : 'btn-primary'} onClick={running ? stop : start}>
          {running ? 'Stop monitoring' : 'Start monitoring'}
        </button>
      </div>
      {fps !== null && fps < MIN_FPS && (
        <p className="mt-3 text-sm text-amber-800">⚠ Running too slowly for reliable detection. Keep this tab visible and close other heavy apps.</p>
      )}
      {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
    </section>
  );
}
