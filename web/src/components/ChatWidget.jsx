import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { post } from "../api/client";

// Widget du « Conseiller Laurentien » (section 7, A.9). Le texte de l'agent est affiché
// comme TEXTE (jamais en HTML) : aucune injection de script possible par la réponse.
export default function ChatWidget() {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const endRef = useRef(null);

  // Corps entre accolades : scrollIntoView() renvoie une promesse dans les navigateurs récents, et React
  // prendrait toute valeur renvoyée par un effet pour une fonction de nettoyage (écran blanc).
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages]);

  async function send(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    setBusy(true);
    try {
      const r = await post("/chat/messages", {
        message: text,
        session_id: sessionId,
        language: i18n.language,
      });
      setSessionId(r.session_id);
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: r.answer,
          sources: r.sources,
          id: r.message_id,
          live: r.live_data,
          refused: r.refused,
        },
      ]);
    } catch (err) {
      setMessages((m) => [
        ...m,
        { role: "assistant", text: t(err.code === "rate_limited" ? "errors.rate_limited" : "chat.error") },
      ]);
    } finally {
      setBusy(false);
    }
  }

  async function rate(msg, helpful) {
    await post("/chat/feedback", { message_id: msg.id, session_id: sessionId, helpful }).catch(() => {});
    setMessages((m) => m.map((x) => (x === msg ? { ...x, rated: helpful ? "up" : "down" } : x)));
  }

  return (
    <div className="chat">
      {open && (
        <section className="chat-panel" aria-label={t("chat.title")}>
          <header className="chat-header">
            <strong>{t("chat.title")}</strong>
            <button className="btn-icon" onClick={() => setOpen(false)} aria-label={t("common.close")}>
              ×
            </button>
          </header>
          <p className="chat-disclaimer">{t("chat.disclaimer")}</p>
          <div className="chat-messages" aria-live="polite">
            {messages.length === 0 && <p className="muted">{t("chat.welcome")}</p>}
            {messages.map((m, i) => (
              <div key={i} className={`chat-msg chat-${m.role}`}>
                <p>{m.text}</p>
                {m.live && (
                  <p className="small">
                    <Link to={m.live.url}>{t("chat.see_product")}</Link>
                  </p>
                )}
                {m.sources?.length > 0 && (
                  <p className="chat-sources small">
                    {t("chat.sources")} {m.sources.map((s) => s.title).join(" · ")}
                  </p>
                )}
                {m.role === "assistant" && m.id && (
                  <div className="chat-rate">
                    {m.rated ? (
                      <span className="small muted">{t("chat.thanks")}</span>
                    ) : (
                      <>
                        <button
                          className="btn-icon"
                          onClick={() => rate(m, true)}
                          aria-label={t("chat.helpful")}
                        >
                          👍
                        </button>
                        <button
                          className="btn-icon"
                          onClick={() => rate(m, false)}
                          aria-label={t("chat.not_helpful")}
                        >
                          👎
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>
            ))}
            {busy && <p className="muted small">{t("chat.typing")}</p>}
            <div ref={endRef} />
          </div>
          <form onSubmit={send} className="chat-form">
            <label className="sr-only" htmlFor="chat-input">
              {t("chat.placeholder")}
            </label>
            <input
              id="chat-input"
              value={input}
              maxLength={1000}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t("chat.placeholder")}
            />
            <button className="btn btn-primary" disabled={busy || !input.trim()}>
              {t("chat.send")}
            </button>
          </form>
        </section>
      )}
      {!open && (
        <button className="chat-toggle btn btn-primary" onClick={() => setOpen(true)} aria-expanded={open}>
          💬 {t("chat.open")}
        </button>
      )}
    </div>
  );
}
