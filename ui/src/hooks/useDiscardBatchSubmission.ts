import { useCallback, useState } from "react";
import type {
  DiscardGameAction,
  GameAction,
  GameState,
  ResourceCard,
} from "../utils/api.types";
import { postAction } from "../utils/apiClient";

type SubmitDiscardBatchParams = {
  discardActionType: DiscardGameAction[1];
  gameId: string;
  humanColor: GameAction[0];
  resources: ResourceCard[];
  onProgress?: (gameState: GameState) => void;
};

export function useDiscardBatchSubmission() {
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submitDiscardBatch = useCallback(
    async ({
      discardActionType,
      gameId,
      humanColor,
      resources,
      onProgress,
    }: SubmitDiscardBatchParams): Promise<GameState> => {
      setIsSubmitting(true);
      let nextGameState: GameState | null = null;
      try {
        for (const resource of resources) {
          const action: GameAction = [humanColor, discardActionType, resource];
          nextGameState = await postAction(gameId, action);
          onProgress?.(nextGameState);
        }

        if (nextGameState === null) {
          throw new Error("Discard batch submitted with no resources selected.");
        }

        return nextGameState;
      } finally {
        setIsSubmitting(false);
      }
    },
    [],
  );

  return { isSubmitting, submitDiscardBatch };
}
