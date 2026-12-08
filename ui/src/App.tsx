import { BrowserRouter as Router, Routes, Route } from "react-router-dom";
import { SnackbarProvider } from "notistack";
import { createTheme, ThemeProvider } from "@mui/material/styles";
import Fade from "@mui/material/Fade";

import GameScreen from "./pages/GameScreen";
import HomePage from "./pages/HomePage";
import { StateProvider } from "./store";

import "./App.scss";
import ReplayScreen from "./pages/ReplayScreen";

const theme = createTheme({
  palette: {
    primary: { main: "#a5462a", contrastText: "#fff8ec" },
    secondary: { main: "#3d6b35", contrastText: "#fff8ec" },
    text: { primary: "#3a2a1a", secondary: "#6b5640" },
    background: { paper: "#f5ecd7", default: "#f5ecd7" },
  },
  typography: {
    fontFamily: '"Nunito", "Roboto", sans-serif',
    button: { fontWeight: 800, letterSpacing: "0.04em" },
  },
  shape: { borderRadius: 10 },
  components: {
    MuiButton: {
      styleOverrides: {
        contained: {
          boxShadow: "0 3px 0 rgb(0 0 0 / 25%)",
          "&:active": { boxShadow: "0 1px 0 rgb(0 0 0 / 25%)", transform: "translateY(2px)" },
        },
      },
    },
    MuiDialog: {
      styleOverrides: {
        paper: { border: "1px solid #cdb98b", borderRadius: 16 },
      },
    },
  },
});

function App() {
  return (
    <ThemeProvider theme={theme}>
      <StateProvider>
        <SnackbarProvider
          classes={{ containerRoot: "snackbar-container" }}
          maxSnack={1}
          autoHideDuration={1000}
          TransitionComponent={Fade}
          TransitionProps={{ timeout: 100 }}
        >
          <Router>
            <Routes>
              <Route
                path="/games/:gameId/states/:stateIndex"
                element={<GameScreen replayMode={true} />}
              />
              <Route path="/replays/:gameId" element={<ReplayScreen />} />
              <Route
                path="/games/:gameId"
                element={<GameScreen replayMode={false} />}
              />
              <Route path="/" element={<HomePage />} />
            </Routes>
          </Router>
        </SnackbarProvider>
      </StateProvider>
    </ThemeProvider>
  );
}

export default App;
