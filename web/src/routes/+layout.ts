// Statuscord's dashboard is a client-rendered single-page app: FastAPI serves the same
// `200.html` shell for /dashboard/** and /studio/**, and the router takes over in the browser.
export const ssr = false;
export const prerender = false;
