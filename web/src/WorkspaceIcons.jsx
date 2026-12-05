import React from "react";

const lines = {
  overview: "M3 10 12 3l9 7v10h-6v-6H9v6H3z",
  experiments: "M9 3h6m-5 0v7L5 19a1 1 0 0 0 1 2h12a1 1 0 0 0 1-2l-5-9V3M8 15h8",
  plus: "M12 5v14M5 12h14",
  findings: "m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5",
  reports: "M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6",
  database: "M3 6c0-4 18-4 18 0s-18 4-18 0zm0 0v12c0 4 18 4 18 0V6M3 12c0 4 18 4 18 0",
  chevron: "m6 9 6 6 6-6",
  arrow: "M4 12h15m-6-6 6 6-6 6"
};

export function Icon({ name }) {
  return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={lines[name]} /></svg>;
}

export function BrandMark() {
  return <svg className="wordmark-mark" viewBox="0 0 36 36" aria-hidden="true"><path fill="#075479" d="M3 11 19 3l13 6-2 12-13 7-6-3 7-4 6-3 1-5-6-3-10 5-1 14-6 3z" /></svg>;
}
