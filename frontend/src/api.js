import { url } from "./config.js";

const json = async (href) => {
  const res = await fetch(href);
  if (!res.ok) throw new Error(`${href}: ${res.status}`);
  return res.json();
};

export const fetchGeometry = () => json(url("/api/geometry"));
export const fetchTrains = () => json(url("/api/trains"));
