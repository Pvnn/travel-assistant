// What the agent did, as small steps. Never its reasoning or tool arguments.
const LABELS = {
  update_trip_request: ["Saving your trip", "Saved your trip"],
  save_stated_fact: ["Noting that", "Noted that"],
  save_inferred_fact: ["Noting that", "Noted that"],
  search_properties: ["Searching for stays", "Searched for stays"],
  search_text: ["Looking that up", "Looked that up"],
  search_place_info: ["Searching the web", "Searched the web"],
  get_schema: ["Checking our records", "Checked our records"],
  run_query: ["Checking our records", "Checked our records"],
};

function Tick() {
  return (
    <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
      <path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

export default function ToolSteps({ steps }) {
  if (!steps.length) return null;
  return (
    <ul className="steps">
      {steps.map((step) => {
        const [doing, done] = LABELS[step.name] ?? ["Working", "Done"];
        return (
          <li key={step.id}>
            {step.done && <Tick />}
            {step.done ? done : `${doing}…`}
          </li>
        );
      })}
    </ul>
  );
}
