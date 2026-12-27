import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@ui-sdk/react/select";

interface PickListProps<Value extends string> {
  label: string; // what screen readers call the list
  items: { value: Value; label: string; inner?: boolean }[]; // `inner`: one of those under the item before it
  value: Value;
  onPick: (value: Value) => void;
}

// A list to pick one value from.
export function PickList<Value extends string>({ label, items, value, onPick }: PickListProps<Value>) {
  return (
    <Select<Value> items={items} value={value} onValueChange={(picked) => picked && onPick(picked)}>
      <SelectTrigger aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value} className={item.inner ? "inner" : undefined}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
