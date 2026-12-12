import { toaster } from "@decky/api";
import { launchOption } from "../api";
import { copyText } from "../clipboard";
import { S } from "../strings";
import { loadValue, saveValue } from "./persist";
import { Hint, PlainButton } from "./theme";

const KEY_COPIED = "haqgen.launchCopied";

/** Whether the launch option was copied once; until then the panel shows the button too. */
export function launchCopied(): boolean {
  return loadValue(KEY_COPIED) === "1";
}

async function copyLaunchOption() {
  const text = await launchOption();
  const ok = await copyText(text);
  if (ok) saveValue(KEY_COPIED, "1");
  toaster.toast({ title: S.title, body: ok ? S.copied : S.copyFailed(text) });
}

export function LaunchSection() {
  return (
    <>
      <PlainButton onClick={copyLaunchOption}>{S.copyLaunch}</PlainButton>
      <Hint>{S.launchHow}</Hint>
    </>
  );
}
