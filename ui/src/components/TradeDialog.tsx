import { useEffect, useMemo, useState } from "react";
import cn from "classnames";
import {
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Tab,
  Tabs,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import RemoveIcon from "@mui/icons-material/Remove";

import type {
  Color,
  GameAction,
  GameState,
  MaritimeTradeAction,
  ResourceCard,
} from "../utils/api.types";
import { RESOURCE_INFO, RESOURCE_ORDER } from "../utils/resources";
import { playerKey } from "../utils/stateUtils";

import "./TradeDialog.scss";

type Counts = Record<ResourceCard, number>;
const EMPTY: Counts = { WOOD: 0, BRICK: 0, SHEEP: 0, WHEAT: 0, ORE: 0 };
const MAX_ASK = 9;

type TradeDialogProps = {
  open: boolean;
  onClose: () => void;
  gameState: GameState;
  humanColor: Color;
  /** Posts an action to the server; resolves once state is updated. */
  onAction: (action: GameAction) => Promise<void>;
};

function Stepper({
  resource,
  value,
  max,
  onChange,
  disabled,
  hint,
  side,
}: {
  side: "Give" | "Get";
  resource: ResourceCard;
  value: number;
  max: number;
  onChange: (n: number) => void;
  disabled?: boolean;
  hint?: string;
}) {
  const info = RESOURCE_INFO[resource];
  return (
    <div className={cn("stepper", { active: value > 0, disabled })}>
      <div
        className="stepper-card"
        style={{ background: info.color }}
        title={info.label}
      >
        <span>{info.icon}</span>
        {value > 0 && <b>{value}</b>}
      </div>
      <div className="stepper-buttons">
        <IconButton
          size="small"
          aria-label={`${side} less ${info.label}`}
          disabled={disabled || value <= 0}
          onClick={() => onChange(value - 1)}
        >
          <RemoveIcon fontSize="inherit" />
        </IconButton>
        <IconButton
          size="small"
          aria-label={`${side} more ${info.label}`}
          disabled={disabled || value >= max}
          onClick={() => onChange(value + 1)}
        >
          <AddIcon fontSize="inherit" />
        </IconButton>
      </div>
      {hint && <small className="stepper-hint">{hint}</small>}
    </div>
  );
}

export default function TradeDialog({
  open,
  onClose,
  gameState,
  humanColor,
  onAction,
}: TradeDialogProps) {
  const [tab, setTab] = useState<"players" | "bank">("players");
  const [give, setGive] = useState<Counts>(EMPTY);
  const [get, setGet] = useState<Counts>(EMPTY);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) {
      setGive(EMPTY);
      setGet(EMPTY);
      setBusy(false);
    }
  }, [open]);

  const key = playerKey(gameState, humanColor);
  const hand: Counts = useMemo(() => {
    const h = { ...EMPTY };
    RESOURCE_ORDER.forEach((r) => {
      h[r] = gameState.player_state[`${key}_${r}_IN_HAND`] ?? 0;
    });
    return h;
  }, [gameState, key]);

  const giveTotal = RESOURCE_ORDER.reduce((n, r) => n + give[r], 0);
  const getTotal = RESOURCE_ORDER.reduce((n, r) => n + get[r], 0);
  const canOffer = giveTotal > 0 && getTotal > 0 && !busy;

  const maritime = gameState.current_playable_actions.filter(
    (a): a is MaritimeTradeAction => a[1] === "MARITIME_TRADE",
  );
  // Group bank/port trades by what you give: "4 🌲 → any of [...]"
  const bankGroups = useMemo(() => {
    const groups = new Map<string, { resource: ResourceCard; ratio: number; actions: MaritimeTradeAction[] }>();
    maritime.forEach((a) => {
      const given = a[2].slice(0, 4).filter(Boolean) as ResourceCard[];
      const id = `${given.length}-${given[0]}`;
      if (!groups.has(id)) {
        groups.set(id, { resource: given[0], ratio: given.length, actions: [] });
      }
      groups.get(id)!.actions.push(a);
    });
    return [...groups.values()].sort(
      (a, b) => RESOURCE_ORDER.indexOf(a.resource) - RESOURCE_ORDER.indexOf(b.resource),
    );
  }, [maritime]);

  const offer = async () => {
    const value = [
      ...RESOURCE_ORDER.map((r) => give[r]),
      ...RESOURCE_ORDER.map((r) => get[r]),
    ];
    setBusy(true);
    try {
      await onAction([humanColor, "OFFER_TRADE", value]);
      onClose();
    } catch {
      // Error snackbar is shown by onAction; keep dialog open so the user can adjust or retry.
    } finally {
      setBusy(false);
    }
  };

  const bank = async (action: MaritimeTradeAction) => {
    setBusy(true);
    try {
      await onAction(action);
    } catch {
      // Error snackbar is shown by onAction.
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} className="trade-dialog" maxWidth="sm" fullWidth>
      <DialogTitle>Trade</DialogTitle>
      <Tabs
        value={tab}
        onChange={(_, v) => setTab(v)}
        variant="fullWidth"
        className="trade-tabs"
      >
        <Tab value="players" label="With players" />
        <Tab value="bank" label={`Bank & ports${maritime.length ? "" : " (none)"}`} />
      </Tabs>
      <DialogContent>
        {tab === "players" ? (
          <div className="player-trade">
            <section>
              <h3>You give</h3>
              <div className="stepper-row">
                {RESOURCE_ORDER.map((r) => (
                  <Stepper
                    key={r}
                    side="Give"
                    resource={r}
                    value={give[r]}
                    max={hand[r]}
                    disabled={hand[r] === 0 || get[r] > 0}
                    hint={`have ${hand[r]}`}
                    onChange={(n) => setGive({ ...give, [r]: n })}
                  />
                ))}
              </div>
            </section>
            <div className="trade-arrow">⇅</div>
            <section>
              <h3>You get</h3>
              <div className="stepper-row">
                {RESOURCE_ORDER.map((r) => (
                  <Stepper
                    key={r}
                    side="Get"
                    resource={r}
                    value={get[r]}
                    max={MAX_ASK}
                    disabled={give[r] > 0}
                    onChange={(n) => setGet({ ...get, [r]: n })}
                  />
                ))}
              </div>
            </section>
            <p className="trade-note">
              Every bot hears the offer and decides for itself; bots trade when it
              helps them build, and get stingy once you're close to winning. You
              pick who to trade with among those who accept.
            </p>
          </div>
        ) : (
          <div className="bank-trade">
            {bankGroups.length === 0 && (
              <p className="trade-note">
                You need 4 of a kind (3 with a 3:1 port, 2 with a matching 2:1
                port) to trade with the bank.
              </p>
            )}
            {bankGroups.map(({ resource, ratio, actions }) => (
              <div className="bank-row" key={`${ratio}-${resource}`}>
                <div className="bank-give">
                  <span className="bank-ratio">{ratio}×</span>
                  <span
                    className="mini-card"
                    style={{ background: RESOURCE_INFO[resource].color }}
                    title={RESOURCE_INFO[resource].label}
                  >
                    {RESOURCE_INFO[resource].icon}
                  </span>
                  <span className="bank-arrow">→</span>
                </div>
                <div className="bank-options">
                  {actions
                    .slice()
                    .sort(
                      (a, b) =>
                        RESOURCE_ORDER.indexOf(a[2][4] as ResourceCard) -
                        RESOURCE_ORDER.indexOf(b[2][4] as ResourceCard),
                    )
                    .map((a) => {
                      const target = a[2][4] as ResourceCard;
                      return (
                        <button
                          key={target}
                          className="mini-card option"
                          style={{ background: RESOURCE_INFO[target].color }}
                          title={`Get 1 ${RESOURCE_INFO[target].label}`}
                          disabled={busy}
                          onClick={() => bank(a)}
                        >
                          {RESOURCE_INFO[target].icon}
                        </button>
                      );
                    })}
                </div>
              </div>
            ))}
          </div>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} color="inherit">
          {tab === "bank" ? "Done" : "Cancel"}
        </Button>
        {tab === "players" && (
          <Button variant="contained" color="secondary" disabled={!canOffer} onClick={offer}>
            Offer to bots
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
