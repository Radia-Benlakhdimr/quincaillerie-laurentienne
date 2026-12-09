# ADR-0004 — Stockage des jetons d'authentification

- **Statut** : accepté
- **Contexte** : question d'entrevue « Où stockez-vous les jetons et pourquoi? ». Trois clients aux contraintes différentes.
- **Décision** :

| Client | Jeton d'accès (JWT, 15 min) | Jeton de rafraîchissement (opaque, 7 jours, rotation) |
|---|---|---|
| Web | **mémoire JavaScript** seulement | **témoin httpOnly, Secure, SameSite=Strict**, chemin `/api/v1/auth` |
| Mobile | mémoire | **SecureStore** (Keychain iOS / Keystore Android) |
| Bureau | mémoire | **mémoire** (fermer l'application = se déconnecter) |

- **Raisons** :
  - `localStorage` est lisible par tout script : une seule faille XSS volerait la session. Un témoin httpOnly est
    invisible au JavaScript ; `SameSite=Strict` bloque la CSRF ; la réécriture Vercel rend l'API « même origine ».
  - Les clients natifs n'ont pas de témoins de navigateur : ils envoient `X-Client-Type: mobile|desktop` et reçoivent le
    jeton de rafraîchissement dans le corps de la réponse, stocké dans le coffre du système (mobile) ou en mémoire (bureau).
  - Le serveur ne stocke que l'**empreinte SHA-256** des jetons de rafraîchissement ; la **réutilisation** d'un jeton déjà
    utilisé révoque toute la famille (détection de vol).
  - Un changement de rôle ou une désactivation invalide immédiatement les jetons d'accès (rôle comparé à chaque requête).
- **Conséquences** : rechargement de la page web = un appel `/auth/refresh` ; l'application de bureau demande une
  connexion (avec MFA) à chaque démarrage — acceptable pour un poste partagé en magasin.
