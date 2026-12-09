// Panier invité (non connecté) : seulement des identifiants et des quantités, jamais de prix.
// Il est fusionné au panier serveur à la connexion (A-ORD-01).
const KEY = "ql_guest_cart";

function read() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "[]");
  } catch {
    return [];
  }
}

export function guestCart() {
  return read();
}

export function addToGuestCart(productId, quantity) {
  const items = read();
  const line = items.find((i) => i.product_id === productId);
  if (line) line.quantity = Math.min(20, line.quantity + quantity);
  else items.push({ product_id: productId, quantity: Math.min(20, quantity) });
  localStorage.setItem(KEY, JSON.stringify(items));
  return items;
}

export function takeGuestCart() {
  const items = read();
  localStorage.removeItem(KEY);
  return items;
}
