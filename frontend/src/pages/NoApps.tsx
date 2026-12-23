import NewAppForm from "./NewAppForm";
import "../shared/shared.css";

// What the Apps page and the Live map show before there is any app.
export function NoApps({ isAdmin }: { isAdmin: boolean }) {
  return (
    <div className="state-box">
      <h1>No apps yet</h1>
      <p>Add an app to give it a key, limits and a budget.</p>
      {isAdmin && <NewAppForm />}
    </div>
  );
}
