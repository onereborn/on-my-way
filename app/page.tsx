import LoggedInOnly from "./LoggedInOnly";
import Planner from "./Planner";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col">
      <h1 className="sr-only">OnMyWay</h1>
      <LoggedInOnly>
        <Planner />
      </LoggedInOnly>
    </main>
  );
}
