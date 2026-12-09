# 7. Conception détaillée

## 7.1 Interaction de conception — paiement concurrent (défi A-D1)

Deux clients achètent la **dernière unité** au même moment. Le verrou de ligne PostgreSQL sérialise l'accès.

```mermaid
sequenceDiagram
    participant A as Client A
    participant B as Client B
    participant R as routers.orders
    participant O as services.orders
    participant I as services.inventory
    participant DB as PostgreSQL
    par
        A->>R: POST /checkout
        R->>O: checkout(userA)
        O->>I: lock_rows(store, [p])
        I->>DB: SELECT … FROM inventory WHERE … FOR UPDATE
        DB-->>I: ligne verrouillée (on_hand=1, reserved=0)
    and
        B->>R: POST /checkout
        R->>O: checkout(userB)
        O->>I: lock_rows(store, [p])
        I->>DB: SELECT … FOR UPDATE
        Note over DB: B attend la fin de la transaction de A
    end
    I->>DB: UPDATE reserved = 1, INSERT stock_movements
    O->>DB: COMMIT (A)
    DB-->>I: ligne livrée à B (on_hand=1, reserved=1)
    I-->>O: disponible = 0 < 1
    O->>DB: ROLLBACK (B)
    R-->>A: 201 checkout_url
    R-->>B: 409 insufficient_stock
```

Filet de sécurité : la contrainte `CHECK (reserved <= on_hand)` refuse toute écriture incohérente même en cas de bogue.
Ordre de verrouillage fixe (promo → stock par `product_id` croissant) dans `checkout()` et `_release_all()` :
aucun interblocage. Preuve : `tests/test_orders.py::test_concurrency_50_buyers_5_units`.

## 7.2 Interaction de conception — webhook idempotent (défi A-D3)

```mermaid
sequenceDiagram
    participant S as Stripe
    participant R as routers.orders.stripe_webhook
    participant P as services.payments
    participant O as services.orders
    participant DB as PostgreSQL
    S->>R: POST (corps brut, Stripe-Signature)
    R->>P: verify_webhook(payload, header)
    P-->>R: événement (ou ValueError → 400)
    R->>O: handle_stripe_event(event)
    O->>DB: INSERT payment_events … ON CONFLICT DO NOTHING RETURNING id
    alt déjà vu
        DB-->>O: aucune ligne
        O-->>R: "duplicate"
    else nouveau
        O->>DB: SELECT order FOR UPDATE
        O->>DB: UPDATE inventory, INSERT stock_movements, UPDATE order (paid)
        O->>DB: COMMIT (événement + vente dans la MÊME transaction)
        O-->>R: "processed"
    end
    R-->>S: 200
```

## 7.3 Contrôle d'accès (défi A-D4)

```mermaid
sequenceDiagram
    participant K as Commis (magasin 2)
    participant D as core.deps
    participant R as routers.staff
    participant O as services.orders
    K->>D: Authorization: Bearer (rôle clerk, mfa=true)
    D->>D: décoder JWT, recharger l'utilisateur, comparer le rôle
    D->>D: require_roles(clerk|manager|admin) + MFA complétée
    D->>R: CurrentUser
    R->>R: check_store_access(user, store_id=1)
    R-->>K: 403 store_forbidden (le magasin 1 n'est pas affecté)
    Note over R,O: Lecture d'une commande d'un autre magasin :<br/>staff_get_order filtre par magasins affectés → 404
```

## 7.4 Classes de conception — API (couches)

```mermaid
classDiagram
    direction TB
    class Router {
        <<FastAPI APIRouter>>
        valide les entrées (Pydantic)
        appelle un service
        aucune règle d'affaires
    }
    class Deps {
        <<core.deps>>
        +current_user()
        +require_roles(*roles, mfa)
        +check_store_access(user, store)
    }
    class Service {
        <<app.services>>
        règles d'affaires
        transactions et verrous
    }
    class Model {
        <<SQLAlchemy>>
        tables + contraintes
    }
    class Schema {
        <<Pydantic>>
        entrée / sortie
        extra=ignore (prix client)
    }
    Router --> Deps
    Router --> Schema
    Router --> Service
    Service --> Model
```

## 7.5 Classes de conception — application de bureau (MVVM)

```mermaid
classDiagram
    direction LR
    class ShellViewModel {
        +Current : ViewModelBase
        +Navigation : NavItem[]
        +Stores : Store[]
        +SelectedStore
        +IsOnline
        +LogoutCommand
        +ToggleLanguageCommand
        +OpenWorkspaceAsync()
    }
    class ViewModelBase {
        <<abstract>>
        +IsBusy
        +Error
        +Info
        #RunAsync(action)
        #DescribeError(ApiException)
    }
    class LoginViewModel
    class MfaViewModel
    class DashboardViewModel
    class PreparationViewModel
    class PickupViewModel
    class InventoryViewModel
    class ReceptionViewModel
    class ApprovalsViewModel
    class IStaffApi {
        <<interface>>
    }
    class StaffApi
    class ApiClient {
        +GetAsync~T~()
        +PostAsync~T~()
        +TryRefreshAsync()
        +ConnectivityChanged
    }
    class Session {
        +AccessToken (mémoire)
        +RefreshToken (mémoire)
        +User
        +CurrentStore
        +Expired
    }
    class Localizer {
        +this[key]
        +SetLanguage(fr|en)
    }
    ViewModelBase <|-- ShellViewModel
    ViewModelBase <|-- LoginViewModel
    ViewModelBase <|-- MfaViewModel
    ViewModelBase <|-- DashboardViewModel
    ViewModelBase <|-- PreparationViewModel
    ViewModelBase <|-- PickupViewModel
    ViewModelBase <|-- InventoryViewModel
    ViewModelBase <|-- ReceptionViewModel
    ViewModelBase <|-- ApprovalsViewModel
    IStaffApi <|.. StaffApi
    StaffApi --> ApiClient
    ApiClient --> Session
    ShellViewModel --> IStaffApi
    PreparationViewModel --> IStaffApi
    PickupViewModel --> IStaffApi
    ViewModelBase --> Localizer
```

Les vues WPF (`desktop/src/QL.Desktop/Views`) ne contiennent que de la présentation ; tout est testé dans
`QL.Desktop.Core.Tests` (24 tests xUnit) sans ouvrir de fenêtre.
