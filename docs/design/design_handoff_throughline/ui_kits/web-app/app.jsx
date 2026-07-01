/* Throughline web kit — app root */
const { useState: useStateApp } = React;

function App() {
  const [active, setActive] = useStateApp("forecast");
  const [persona, setPersona] = useStateApp("Controls engineer");
  const [theme, setTheme] = useStateApp(() => localStorage.getItem("tl-theme") || "light");
  React.useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("tl-theme", theme);
  }, [theme]);
  const screens = {
    schedule: ScheduleScreen,
    health: HealthScreen,
    forecast: ForecastScreen,
    optioneering: OptioneeringScreen,
    narrative: NarrativeScreen,
    portfolio: PortfolioScreen,
    baseline: BaselineCompareScreen,
  };
  const Screen = screens[active];
  return (
    <AppShell active={active} onNav={setActive} persona={persona} onPersona={setPersona} theme={theme} onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}>
      {active === "portfolio" ? <PortfolioScreen onOpenProject={() => setActive("forecast")} /> : <Screen />}
    </AppShell>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
