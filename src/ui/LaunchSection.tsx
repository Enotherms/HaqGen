import { S } from "../strings";
import { Hint, PlainButton } from "./theme";

export function LaunchSection({ onCopy }: { onCopy: () => void }) {
  return (
    <>
      <PlainButton onClick={onCopy}>{S.copyLaunch}</PlainButton>
      <Hint>{S.launchHow}</Hint>
    </>
  );
}
