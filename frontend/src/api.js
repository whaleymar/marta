const json = async (url) => {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: ${res.status}`);
  return res.json();
};

export const fetchGeometry = () => json("/api/geometry");
export const fetchTrains = () => json("/api/trains");
