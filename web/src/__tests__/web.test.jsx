import { screen, waitFor, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import i18n from "../i18n";
import fr from "../i18n/fr.json";
import en from "../i18n/en.json";
import { api, setAccessToken } from "../api/client";
import { addToGuestCart, takeGuestCart } from "../hooks/guestCart";
import { money } from "../hooks/format";
import Cart from "../pages/Cart";
import ChatWidget from "../components/ChatWidget";
import { Login } from "../pages/Auth";
import { RequireRole } from "../components/Guards";
import { ErrorBox } from "../components/ui";
import { mockFetch, renderApp } from "./helpers";

const client = {
  id: "u1",
  email: "c@ex.test",
  role: "client",
  first_name: "Julie",
  last_name: "Roy",
  language: "fr",
  email_verified: true,
  mfa_enabled: false,
  marketing_opt_in: false,
  store_ids: [],
};
const tokens = (user = client) => ({
  access_token: "acc",
  token_type: "bearer",
  expires_in: 900,
  mfa_required: user.role !== "client",
  mfa_setup_required: false,
  refresh_token: null,
  user,
});

beforeEach(() => {
  localStorage.clear();
  setAccessToken(null);
  i18n.changeLanguage("fr");
});

function flatKeys(obj, prefix = "") {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" && !Array.isArray(v) ? flatKeys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("i18n (ENF-10)", () => {
  it("le français et l'anglais ont exactement les mêmes clés", () => {
    expect(flatKeys(fr).sort()).toEqual(flatKeys(en).sort());
  });
  it("le français est la langue par défaut", () => {
    expect(i18n.language).toBe("fr");
  });
});

describe("format", () => {
  it("affiche l'argent à partir de cents entiers", () => {
    expect(money(1999, "fr").replace(/\s/g, " ")).toMatch(/19,99/);
    expect(money(1999, "en")).toMatch(/19\.99/);
  });
});

describe("client API", () => {
  it("rafraîchit une fois le jeton expiré puis rejoue la requête", async () => {
    let n = 0;
    const calls = mockFetch({
      "GET /me": () => (n++ === 0 ? { status: 401, body: { code: "token_expired" } } : { body: client }),
      "POST /auth/refresh": { body: tokens() },
    });
    setAccessToken("vieux");
    const me = await api("/me");
    expect(me.email).toBe("c@ex.test");
    expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual(["GET /me", "POST /auth/refresh", "GET /me"]);
    expect(calls[2].headers.Authorization).toBe("Bearer acc");
  });
  it("n'écrit jamais le jeton d'accès dans localStorage (XSS)", async () => {
    mockFetch({ "POST /auth/refresh": { body: tokens() } });
    setAccessToken("secret-jeton");
    expect(JSON.stringify({ ...localStorage })).not.toContain("secret-jeton");
  });
});

describe("panier invité", () => {
  it("garde seulement id + quantité (jamais de prix) et plafonne à 20", () => {
    addToGuestCart(5, 15);
    addToGuestCart(5, 10);
    const items = takeGuestCart();
    expect(items).toEqual([{ product_id: 5, quantity: 20 }]);
    expect(takeGuestCart()).toEqual([]);
  });
});

describe("connexion", () => {
  it("fusionne le panier invité à la connexion d'un client", async () => {
    addToGuestCart(7, 2);
    const calls = mockFetch({
      "POST /auth/refresh": { status: 401, body: { code: "refresh_invalid" } },
      "POST /auth/login": { body: tokens() },
      "POST /cart/merge": { body: {} },
    });
    renderApp(
      <Routes>
        <Route path="/" element={<Login />} />
      </Routes>,
    );
    await userEvent.type(screen.getByLabelText("Courriel"), "c@ex.test");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "un-bon-mot-de-passe");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/cart/merge")).toBe(true));
    const merge = calls.find((c) => c.path === "/cart/merge");
    expect(JSON.parse(merge.body)).toEqual({ items: [{ product_id: 7, quantity: 2 }] });
  });
  it("affiche un message traduit pour un mauvais mot de passe", async () => {
    mockFetch({
      "POST /auth/refresh": { status: 401, body: {} },
      "POST /auth/login": { status: 401, body: { code: "invalid_credentials" } },
    });
    renderApp(
      <Routes>
        <Route path="/" element={<Login />} />
      </Routes>,
    );
    await userEvent.type(screen.getByLabelText("Courriel"), "c@ex.test");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Courriel ou mot de passe invalide.");
  });
});

describe("routes protégées", () => {
  it("redirige un visiteur vers la connexion", async () => {
    mockFetch({ "POST /auth/refresh": { status: 401, body: {} } });
    renderApp(
      <Routes>
        <Route
          path="/admin"
          element={
            <RequireRole roles={["admin"]}>
              <p>secret</p>
            </RequireRole>
          }
        />
        <Route path="/login" element={<p>page de connexion</p>} />
      </Routes>,
      { route: "/admin" },
    );
    expect(await screen.findByText("page de connexion")).toBeInTheDocument();
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
  });
});

describe("panier", () => {
  const cart = {
    store_id: 1,
    subtotal_cents: 39998,
    discount_cents: 0,
    gst_cents: 2000,
    qst_cents: 3990,
    total_cents: 45988,
    applied_promotions: [],
    unavailable_product_ids: [],
    items: [
      {
        product_id: 1,
        sku: "PER-1",
        name_fr: "Perceuse",
        name_en: "Drill",
        image_url: null,
        quantity: 2,
        unit_price_cents: 19999,
        discount_cents: 0,
        line_total_cents: 39998,
        available_in_store: true,
        availability_status: "in_stock",
      },
    ],
  };
  it("affiche les montants calculés par le serveur et n'envoie aucun prix au paiement", async () => {
    const calls = mockFetch({
      "POST /auth/refresh": { body: tokens() },
      "GET /cart": { body: cart },
      "GET /stores": { body: [{ id: 1, name: "Saint-Jérôme" }] },
      "POST /checkout": { body: { checkout_url: "about:blank", order_id: "o1" } },
    });
    const assign = vi.fn();
    Object.defineProperty(window, "location", { value: { ...window.location, assign }, writable: true });
    renderApp(<Cart />);
    expect(await screen.findByText("Perceuse")).toBeInTheDocument();
    expect(screen.getByText(/459,88/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Payer" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("about:blank"));
    const body = JSON.parse(calls.find((c) => c.path === "/checkout").body);
    expect(body).toEqual({});
  });
  it("bloque le paiement si un article manque dans le magasin", async () => {
    mockFetch({
      "POST /auth/refresh": { body: tokens() },
      "GET /cart": {
        body: {
          ...cart,
          unavailable_product_ids: [1],
          items: [{ ...cart.items[0], available_in_store: false }],
        },
      },
      "GET /stores": { body: [{ id: 1, name: "Saint-Jérôme" }] },
    });
    renderApp(<Cart />);
    expect(await screen.findByText("Quantité non disponible dans ce magasin")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Payer" })).toBeDisabled();
  });
});

describe("agent conversationnel", () => {
  it("affiche la réponse comme texte (pas de HTML) avec ses sources", async () => {
    mockFetch({
      "POST /auth/refresh": { status: 401, body: {} },
      "POST /chat/messages": {
        body: {
          session_id: "s1",
          message_id: 3,
          answer: "<img src=x onerror=alert(1)> 30 jours",
          refused: false,
          language: "fr",
          sources: [{ title: "Politique de retour et d'échange", slug: "politique-retours-fr" }],
          latency_ms: 20,
        },
      },
      "POST /chat/feedback": { body: { detail: "ok" } },
    });
    const { container } = renderApp(<ChatWidget />);
    await userEvent.click(screen.getByRole("button", { name: /Conseiller/ }));
    await userEvent.type(screen.getByLabelText("Posez votre question…"), "Retour?");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByText(/30 jours/)).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(/Politique de retour/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Réponse utile" }));
    expect(await screen.findByText("Merci!")).toBeInTheDocument();
  });

  it("ne plante pas quand scrollIntoView renvoie une promesse (navigateurs récents)", async () => {
    const original = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = () => Promise.resolve();
    try {
      mockFetch({
        "POST /auth/refresh": { status: 401, body: {} },
        "POST /chat/messages": {
          body: {
            session_id: "s2",
            message_id: 4,
            answer: "Ouvert de 8 h à 21 h",
            refused: false,
            language: "fr",
            sources: [],
            latency_ms: 10,
          },
        },
      });
      const { unmount } = renderApp(<ChatWidget />);
      await userEvent.click(screen.getByRole("button", { name: /Conseiller/ }));
      await userEvent.type(screen.getByLabelText("Posez votre question…"), "Heures?");
      await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
      expect(await screen.findByText(/8 h à 21 h/)).toBeInTheDocument();
      unmount();
    } finally {
      Element.prototype.scrollIntoView = original;
    }
  });
});

describe("erreurs", () => {
  it("traduit les codes d'erreur et masque les détails techniques", () => {
    renderApp(<ErrorBox error={{ code: "insufficient_stock", message: "SQL..." }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Stock insuffisant");
    expect(screen.getByRole("alert")).not.toHaveTextContent("SQL");
  });
});
