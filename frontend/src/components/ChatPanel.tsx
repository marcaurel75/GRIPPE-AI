import { useState } from "react";
import { envoyerMessageAgent } from "../api/client";
import type { ChatResponse } from "../api/types";

interface Message {
  auteur: "utilisateur" | "agent";
  texte: string;
}

export function ChatPanel() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [envoiEnCours, setEnvoiEnCours] = useState(false);
  const [dernierRoutage, setDernierRoutage] = useState<ChatResponse["routage_log"]>([]);

  async function envoyer(e: React.FormEvent) {
    e.preventDefault();
    const texte = question.trim();
    if (!texte || envoiEnCours) return;

    setMessages((prev) => [...prev, { auteur: "utilisateur", texte }]);
    setQuestion("");
    setEnvoiEnCours(true);
    try {
      const reponse = await envoyerMessageAgent(texte);
      setMessages((prev) => [...prev, { auteur: "agent", texte: reponse.reponse }]);
      setDernierRoutage(reponse.routage_log);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Erreur inconnue";
      setMessages((prev) => [...prev, { auteur: "agent", texte: `Erreur : ${msg}` }]);
    } finally {
      setEnvoiEnCours(false);
    }
  }

  return (
    <div>
      <div data-testid="chat-messages" style={{ minHeight: 120, maxHeight: 300, overflowY: "auto" }}>
        {messages.map((m, i) => (
          <p key={i}>
            <strong>{m.auteur === "utilisateur" ? "Vous" : "Assistant"} :</strong> {m.texte}
          </p>
        ))}
      </div>
      <form onSubmit={envoyer}>
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Posez une question sur la grippe…"
          aria-label="Votre question"
          disabled={envoiEnCours}
        />
        <button type="submit" disabled={envoiEnCours}>
          Envoyer
        </button>
      </form>
      {dernierRoutage.length > 0 && (
        <details style={{ fontSize: "0.75rem", color: "#666", marginTop: 8 }}>
          <summary>Journal de routage (dernière réponse)</summary>
          <ul>
            {dernierRoutage.map((etape, i) => (
              <li key={i}>
                {etape.noeud} → {etape.decision}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
