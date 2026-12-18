// Isolated Chrome content script. Only the extension panel can start an exchange.
if (location.origin === "http://127.0.0.1:8767" && location.pathname === "/career/apply" && !location.search) {
  chrome.runtime.onMessage.addListener((msg, sender, respond) => {
    if (sender.id !== chrome.runtime.id || !sender.url?.startsWith(chrome.runtime.getURL("sidepanel/")) ||
        !["plan","review","selection"].includes(msg?.action)) return;
    const id = crypto.randomUUID();
    const timer = setTimeout(() => finish({error:"等待超时，请检查投递助手页面。"}),120000);
    function finish(value) {
      clearTimeout(timer);
      window.removeEventListener("message",receive);
      respond(value);
    }
    function receive(event) {
      if (event.origin === location.origin && event.source === window &&
          event.data?.from === "jg-page" && event.data.id === id) finish(event.data);
    }
    window.addEventListener("message",receive);
    window.postMessage({...msg,from:"jg-extension",id},location.origin);
    return true;
  });
}
