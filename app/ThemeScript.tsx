"use client";

import { settingsKey } from "./settings";

const script = `try{document.documentElement.dataset.theme=JSON.parse(localStorage.getItem("${settingsKey}")).theme}catch(e){}`;

// Sets the saved colour before the page is first drawn, so it never flashes blue.
// The type only matters on the server: React warns about scripts in the browser.
export default function ThemeScript() {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: script }}
    />
  );
}
