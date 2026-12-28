import { COPY } from "../copy.js";

export default function Hero() {
  return (
    <div className="hero">
      <h1>{COPY.headline}</h1>
      <p>{COPY.subtitle}</p>
    </div>
  );
}
