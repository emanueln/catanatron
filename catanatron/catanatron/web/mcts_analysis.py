from catanatron.players.mcts import StateNode


class GameAnalyzer:
    def __init__(self, num_simulations=100):
        self.num_simulations = num_simulations

    def analyze_win_probabilities(self, game):
        """Uses MCTS to analyze win probabilities from current game state"""
        if game.winning_color() is not None:
            winner = game.winning_color()
            result = {
                winner.value: 100.0,
                **{c.value: 0.0 for c in game.state.colors if c != winner},
            }
            return result

        # Create root node and run simulations, tracking actual winners per color
        root = StateNode(game.state.current_color(), game.copy(), None, prunning=True)
        wins_by_color = {color: 0 for color in game.state.colors}
        decisive_games = 0
        for _ in range(self.num_simulations):
            winner = root.run_simulation()
            if winner is not None:
                wins_by_color[winner] += 1
                decisive_games += 1

        # Calculate probabilities using actual simulation winners
        probabilities = {}
        for color in game.state.colors:
            win_ratio = (
                wins_by_color[color] / decisive_games if decisive_games > 0 else 0.0
            )
            probabilities[color.value] = round(win_ratio * 100, 1)

        return probabilities
