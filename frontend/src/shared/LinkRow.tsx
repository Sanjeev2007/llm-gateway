import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import Icon from "../Icon";
import "./tables.css";

interface LinkRowProps {
  to: string;
  first: ReactNode; // the first cell's content
  className?: string;
  children: ReactNode; // the other cells
}

// A table row that opens a page, with v5's arrow at its end: its column head is <th className="go" />.
// A click anywhere in the row opens it. The link in the first cell is for the keyboard.
export function LinkRow({ to, first, className, children }: LinkRowProps) {
  const navigate = useNavigate();

  return (
    <tr className={className ? `click ${className}` : "click"} onClick={() => navigate(to)}>
      <td>
        {/* The link opens the page itself, so the row mustn't open it a second time. */}
        <Link to={to} onClick={(event) => event.stopPropagation()}>
          {first}
        </Link>
      </td>
      {children}
      <td className="go">
        <Icon>
          <path d="M7 17 17 7M8 7h9v9" />
        </Icon>
      </td>
    </tr>
  );
}
