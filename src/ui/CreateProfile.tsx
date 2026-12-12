import { DropdownItem, PanelSectionRow } from "@decky/ui";
import { useState } from "react";
import { S } from "../strings";

export function CreateProfile({
  games,
  onCreate,
}: {
  games: { app_id: number; name: string }[];
  onCreate: (game: { app_id: number; name: string }) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <PanelSectionRow>
      <DropdownItem
        label={S.createProfile}
        menuLabel={S.createProfileHint}
        layout="below"
        description={games.length ? undefined : S.noGamesToCreate}
        disabled={busy || games.length === 0}
        strDefaultLabel={S.chooseGame}
        rgOptions={games.map((g) => ({ data: g.app_id, label: g.name }))}
        selectedOption={null}
        onChange={async (option) => {
          const game = games.find((g) => g.app_id === option.data);
          if (!game) return;
          setBusy(true);
          try {
            await onCreate(game);
          } finally {
            setBusy(false);
          }
        }}
      />
    </PanelSectionRow>
  );
}
