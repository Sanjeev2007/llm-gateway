import Icon from "../Icon";
import "./shared.css";

// The gateway's mark, in the sidebar and above Login's card.
export function Logo() {
  return (
    <div className="logo">
      <Icon>
        <path d="M4 7h7M4 17h7M13 12h7M11 7l2 5-2 5" />
      </Icon>
    </div>
  );
}
