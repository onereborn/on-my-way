"use client";

import { settingsKey } from "./settings";

const script = `try{
const {theme,look}=JSON.parse(localStorage.getItem("${settingsKey}")),page=document.documentElement;
page.dataset.theme=theme;
page.toggleAttribute("data-dark",look==="dark"||look==="auto"&&matchMedia("(prefers-color-scheme: dark)").matches);
}catch(e){}`;

// Sets the saved colours before the page is first drawn, so it never flashes blue
// or white.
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
