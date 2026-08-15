import { useEffect, useRef, useState } from "react";
import { envoyerMessageAgent } from "../api/client";
import type { ChatResponse } from "../api/types";
import { IconEnvoyer } from "./icons";
import "./ChatPanel.css";

interface Message {
  auteur: "utilisateur" | "agent";
  texte: string;
}

export function ChatPanel() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [envoiEnCours, setEnvoiEnCours] = useState(false);
  // Journal de routage de la DERNIÈRE réponse uniquement (voir
  // backend/agent/agent.py::_messages_du_tour_courant pour la logique équivalente côté serveur).
  const [dernierRoutage, setDernierRoutage] = useState<ChatResponse["routage_log"]>([]);
  // Identifiant de conversation, conservé entre les envois (mémoire
  // multi-tours côté agent) — useRef plutôt que useState car il ne doit
  // jamais déclencher de re-rendu à lui seul.
  const conversationIdRef = useRef<string | undefined>(undefined);
  // Ancre invisible en bas de la liste, utilisée pour le défilement automatique.
  const finRef = useRef<HTMLDivElement>(null);

  // Fait défiler jusqu'au dernier message à chaque nouveau message ou
  // pendant l'indicateur "en train d'écrire".
  useEffect(() => {
    finRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [messages, envoiEnCours]);

  async function envoyer(e: React.FormEvent) {
    e.preventDefault();
    const texte = question.trim();
    if (!texte || envoiEnCours) return;

    // Affiche immédiatement le message utilisateur (optimiste), avant même
    // la réponse du serveur.
    setMessages((prev) => [...prev, { auteur: "utilisateur", texte }]);
    setQuestion("");
    setEnvoiEnCours(true);
    try {
      const reponse = await envoyerMessageAgent(texte, conversationIdRef.current);
      // Mémorise le conversation_id renvoyé, pour que le prochain message
      // soit rattaché à la même conversation côté agent.
      conversationIdRef.current = reponse.conversation_id;
      setMessages((prev) => [...prev, { auteur: "agent", texte: reponse.reponse }]);
      setDernierRoutage(reponse.routage_log);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Erreur inconnue";
      // Affiche l'erreur directement comme un message de l'agent, plutôt
      // qu'un état d'erreur séparé — reste dans le fil de conversation.
      setMessages((prev) => [...prev, { auteur: "agent", texte: `Erreur : ${msg}` }]);
    } finally {
      setEnvoiEnCours(false);
    }
  }

  return (
    <div className="chat-panel">
      <div data-testid="chat-messages" className="chat-messages">
        {messages.length === 0 && (
          <p className="chat-vide">Posez une question sur la prévention, les données ou la grippe saisonnière.</p>
        )}
        {messages.map((m, i) => (
          // Délai d'animation croissant (plafonné à 6) pour un effet
          // d'apparition en cascade sur les premiers messages.
          <div key={i} className={`chat-bulle chat-bulle--${m.auteur}`} style={{ animationDelay: `${Math.min(i, 6) * 30}ms` }}>
            <span className="chat-bulle-auteur">{m.auteur === "utilisateur" ? "Vous" : "Assistant"}</span>
            <p className="chat-bulle-texte">{m.texte}</p>
          </div>
        ))}
        {envoiEnCours && (
          // Indicateur "l'assistant est en train d'écrire" (3 points animés),
          // affiché pendant l'attente de la réponse.
          <div className="chat-bulle chat-bulle--agent chat-bulle--typing" aria-hidden="true">
            <span className="chat-bulle-auteur">Assistant</span>
            <p className="chat-typing">
              <span />
              <span />
              <span />
            </p>
          </div>
        )}
        <div ref={finRef} />
      </div>
      <form onSubmit={envoyer} className="chat-form">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Posez une question sur la grippe…"
          aria-label="Votre question"
          disabled={envoiEnCours}
          className="chat-input"
        />
        <button type="submit" disabled={envoiEnCours} className="chat-envoyer">
          Envoyer
          <IconEnvoyer />
        </button>
      </form>
      {dernierRoutage.length > 0 && (
        // Journal de traçabilité (C8) replié par défaut : consultable sans
        // encombrer l'interface de conversation.
        <details className="chat-routage">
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
