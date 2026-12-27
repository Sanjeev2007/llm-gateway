import NewAppForm from "./NewAppForm";
import "../shared/shared.css";

// What the Apps page and the Live map show before there is any app.
export function NoApps({ isAdmin }: { isAdmin: boolean }) {
  return (
    <div className="state-box">
      <h2>No apps yet</h2>
      {/* A viewer has no button here, so they aren't told to add one. */}
      <p>{isAdmin ? "Add an app to give it a key, limits and a budget." : "Apps show up here once an admin adds them."}</p>
      {isAdmin && <NewAppForm />}
    </div>
  );
}
