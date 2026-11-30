import { IconButton } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import type { GameState } from "../utils/api.types";
import { describeLatest } from "../utils/describeAction";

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
  const message = tradeFellThrough
    ? "No one accepted your offer"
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
