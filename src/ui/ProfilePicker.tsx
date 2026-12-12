import { DropdownItem, Field, PanelSectionRow } from "@decky/ui";
import { ProfileEntry } from "../api";
import { S } from "../strings";

interface Props {
  profiles: ProfileEntry[];
  selected: number | null;
  locked: string | null;
  onSelect: (entry: ProfileEntry) => void;
}

const DEFAULT_KEY = -1;
const key = (appId: number | null) => appId ?? DEFAULT_KEY;

export function ProfilePicker({ profiles, selected, locked, onSelect }: Props) {
  if (locked) {
    return (
      <PanelSectionRow>
        <Field label={S.profile} description={S.profileFollowsGame} bottomSeparator="none">
          {locked}
        </Field>
      </PanelSectionRow>
    );
  }
  const current = profiles.find((p) => p.app_id === selected) ?? profiles[0];
  return (
    <PanelSectionRow>
      <DropdownItem
        label={S.profile}
        menuLabel={S.profile}
        layout="below"
        bottomSeparator="none"
        rgOptions={profiles.map((p) => ({ data: key(p.app_id), label: p.label }))}
        selectedOption={key(current?.app_id ?? null)}
        onChange={(option) => {
          const entry = profiles.find((p) => key(p.app_id) === option.data);
          if (entry) onSelect(entry);
        }}
      />
    </PanelSectionRow>
  );
}
