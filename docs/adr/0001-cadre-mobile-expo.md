# ADR-0001 — Cadre mobile : React Native avec Expo

- **Statut** : accepté (semaine 1)
- **Contexte** : le cahier permet Expo ou .NET MAUI. L'application mobile client doit afficher le catalogue, le panier,
  le suivi, un code QR hors ligne, des notifications et l'agent. L'équipe a déjà un client web React.
- **Options** : (1) React Native + Expo ; (2) .NET MAUI.
- **Décision** : Expo (SDK 58, expo-router, TypeScript).
- **Raisons** : réutilisation des compétences et des patrons du web (TanStack Query, i18next, même format d'erreur) ;
  `expo-secure-store` (Keychain/Keystore) répond directement à l'exigence de stockage des jetons ; build APK simple avec
  EAS ; démonstration immédiate avec Expo Go.
- **Conséquences** : deux écosystèmes JavaScript à maintenir (web, mobile) mais une seule logique d'API ; le bureau
  reste en C# (exigé). Vérification de types avec `tsc` en CI.
