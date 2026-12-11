import { useEffect, useRef } from "react";

import type { Scenario, Vehicle } from "../types";

function drawVehicle(context: CanvasRenderingContext2D, vehicle: Vehicle, x: number, y: number) {
  context.save();
  context.translate(x, y);
  context.rotate(-vehicle.heading);
  context.fillStyle = vehicle.color;
  context.shadowColor = vehicle.color;
  context.shadowBlur = 8;
  context.fillRect(-8, -4, 16, 8);
  context.fillStyle = "#06111c";
  context.fillRect(3, -3, 3, 6);
  context.restore();
}

export function ScenarioReplay({ scenario, frameIndex, onFrameChange }: {
  scenario: Scenario;
  frameIndex: number;
  onFrameChange: (index: number) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frame = scenario.frames[frameIndex] ?? scenario.frames[0];

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !frame) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const width = canvas.width;
    const height = canvas.height;
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#07131f";
    context.fillRect(0, 0, width, height);
    const scale = 5;
    const project = (vehicle: Vehicle) => ({
      x: width / 2 + (vehicle.x - frame.ego.x) * scale,
      y: height / 2 - (vehicle.y - frame.ego.y) * scale,
    });
    const projectPoint = ([x, y]: [number, number]) => ({
      x: width / 2 + (x - frame.ego.x) * scale,
      y: height / 2 - (y - frame.ego.y) * scale,
    });
    for (const lane of scenario.road_geometry) {
      if (lane.polygon.length < 3 || lane.centerline.length < 2) continue;
      const first = projectPoint(lane.polygon[0]);
      context.beginPath();
      context.moveTo(first.x, first.y);
      for (const point of lane.polygon.slice(1)) context.lineTo(projectPoint(point).x, projectPoint(point).y);
      context.closePath();
      context.fillStyle = "#24536b";
      context.fill();
      context.strokeStyle = "rgba(222, 241, 247, 0.62)";
      context.lineWidth = 1.5;
      context.stroke();
      const centerStart = projectPoint(lane.centerline[0]);
      context.beginPath();
      context.setLineDash([6, 8]);
      context.moveTo(centerStart.x, centerStart.y);
      for (const point of lane.centerline.slice(1)) context.lineTo(projectPoint(point).x, projectPoint(point).y);
      context.strokeStyle = "rgba(255, 221, 128, 0.82)";
      context.stroke();
      context.setLineDash([]);
    }
    for (const actor of frame.actors) {
      const point = project(actor);
      if (point.x > -30 && point.x < width + 30 && point.y > -30 && point.y < height + 30) drawVehicle(context, actor, point.x, point.y);
    }
    drawVehicle(context, frame.ego, width / 2, height / 2);
    context.fillStyle = "#d9f9f4";
    context.font = "600 12px ui-monospace, monospace";
    context.fillText(`t ${frame.timestamp_s.toFixed(1)}s`, 18, 26);
    context.fillText(`ego ${frame.ego.speed_mps.toFixed(1)} m/s`, 18, 46);
    if (frame.alerts.length) {
      context.fillStyle = "#ffb4a8";
      context.fillText(frame.alerts[0], 18, height - 20);
    }
  }, [frame, scenario]);

  return (
    <section className="replay-panel panel">
      <div className="panel-heading"><div><p className="eyebrow">15-second evidence window</p><h2>Scenario replay</h2></div><span className="live-badge">MetaDrive map + tracks</span></div>
      <canvas className="replay-canvas" ref={canvasRef} width="760" height="360" aria-label="Top-down scenario replay" />
      <div className="timeline"><input aria-label="Replay timeline" type="range" min="0" max={scenario.frames.length - 1} value={frameIndex} onChange={(event) => onFrameChange(Number(event.target.value))} /><div className="timeline-labels"><span>-10.0s</span><span className="event-label">disengagement t=0</span><span>+5.0s</span></div></div>
    </section>
  );
}
