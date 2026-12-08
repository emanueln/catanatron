import { IconButton } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import type { GameState } from "../utils/api.types";
import { describeLatest } from "../utils/describeAction";
import { colorName } from "../utils/resources";
import { getHumanColor } from "../utils/stateUtils";

// No types exported from notistack;
type SnackbarKey = string | number;

export const snackbarActions =
  (closeSnackbar: (key?: SnackbarKey) => void) => (key: string) => (
    <>
      <IconButton
        size="small"
        aria-label="close"
        color="inherit"
        onClick={() => closeSnackbar(key)}
      >
        <CloseIcon fontSize="small" />
      </IconButton>
    </>
  );

export function dispatchSnackbar(
  enqueueSnackbar: (
    message: string,
    options: { action: (key: string) => React.ReactNode; onClick: () => void },
  ) => SnackbarKey,
  closeSnackbar: (key?: string | number) => void,
  gameState: GameState,
) {
  const last = gameState.action_records[gameState.action_records.length - 1];
  const tradeFellThrough =
    last?.[0][1] === "REJECT_TRADE" && !gameState.is_resolving_trade;
  const offer = [...gameState.action_records]
    .reverse()
    .find((r) => r[0][1] === "OFFER_TRADE");
  const offerer = offer?.[0][0];
  const human = getHumanColor(gameState);
  const message = tradeFellThrough
    ? offerer === human
      ? "No one accepted your offer"
      : `No one took ${offerer ? colorName(offerer) : "the"}'s offer`
    : describeLatest(gameState);
  if (!message) return;
  enqueueSnackbar(
    message,
    {
      action: snackbarActions(closeSnackbar),
      onClick: () => {
        closeSnackbar();
      },
    },
  );
}
