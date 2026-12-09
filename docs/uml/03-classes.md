# 3. Diagrammes de classes

## 3.1 Modèle du domaine (analyse)

Classes métier et associations avec multiplicités. Les noms correspondent aux tables de `api/app/models`.
Les montants sont des entiers en cents (RA-A-04).

```mermaid
classDiagram
    direction LR
    class User {
        +UUID id
        +email : citext
        +role : client|clerk|manager|admin
        +language : fr|en
        +emailVerifiedAt
        +mfaEnabled : bool
        +isActive : bool
        +isStaff() bool
    }
    class Consent {
        +type : privacy|marketing|cookies
        +version
        +grantedAt
        +revokedAt
    }
    class Store {
        +code : SJ|SA|MT
        +name
        +address
        +openingHours : JSONB
    }
    class Category {
        +slug
        +nameFr
        +nameEn
    }
    class Product {
        +sku
        +nameFr
        +nameEn
        +brand
        +priceCents : int
        +specs : JSONB
        +isActive
    }
    class Inventory {
        +onHand : int
        +reserved : int
        +reorderThreshold : int
        +available() int
    }
    class StockMovement {
        +type : sale|reservation|release|reception|adjustment|return|transfer
        +quantity : int
        +reason
        +createdAt
    }
    class Cart
    class CartItem {
        +quantity : 1..20
    }
    class Order {
        +number
        +status
        +subtotalCents
        +discountCents
        +gstCents
        +qstCents
        +totalCents
        +reservationExpiresAt
        +pickupTokenHash
    }
    class OrderItem {
        +quantity
        +unitPriceCents
        +productNameSnapshot
    }
    class OrderStatusHistory {
        +fromStatus
        +toStatus
        +createdAt
    }
    class PaymentEvent {
        +stripeEventId : unique
        +type
        +payload : JSONB
    }
    class Promotion {
        +type : percent|fixed
        +value
        +scope : product|category|order
        +startsAt
        +endsAt
    }
    class PromoCode {
        +code
        +maxUses
        +usedCount
    }
    class AdjustmentRequest {
        +delta
        +reason
        +status : pending|approved|rejected
    }
    class AuditLog {
        +action
        +entity
        +before : JSONB
        +after : JSONB
    }
    class KbDocument {
        +title
        +language
        +version
        +hash
    }
    class DocumentChunk {
        +content
        +embedding : vector
    }

    User "1" --> "*" Consent : donne
    User "*" -- "*" Store : affecté à (StaffAssignment)
    User "1" --> "0..1" Cart : possède
    Cart "1" *-- "0..*" CartItem
    CartItem "*" --> "1" Product
    Cart "*" --> "0..1" Store : magasin de cueillette
    Category "0..1" <-- "*" Category : parent
    Product "*" --> "1" Category
    Product "1" -- "*" Inventory
    Store "1" -- "*" Inventory
    Inventory "1" ..> "*" StockMovement : expliqué par
    User "1" --> "*" Order : passe
    Order "*" --> "1" Store : cueillette
    Order "1" *-- "1..*" OrderItem
    Order "1" *-- "1..*" OrderStatusHistory
    OrderItem "*" --> "1" Product
    Order "*" --> "0..1" PromoCode
    PromoCode "*" --> "1" Promotion
    Promotion "*" --> "0..1" Product
    Promotion "*" --> "0..1" Category
    AdjustmentRequest "*" --> "1" Product
    AdjustmentRequest "*" --> "1" Store
    User "1" --> "*" AuditLog : auteur
    KbDocument "1" *-- "1..*" DocumentChunk
```

**Contraintes (OCL informel)**

- `Inventory` : `onHand ≥ 0 and reserved ≥ 0 and reserved ≤ onHand` (CHECK SQL).
- `Inventory.onHand = Σ StockMovement.quantity` pour les types `sale, reception, adjustment, return, transfer` (requête de vérification `ledger_mismatches`).
- `Order.totalCents = subtotalCents − discountCents + gstCents + qstCents` (CHECK SQL).
- `CartItem.quantity` et `OrderItem.quantity` ∈ [1, 20] (RA-A-07).
- `PromoCode.usedCount ≤ maxUses` (CHECK SQL, A-ORD-10).
- `PaymentEvent.stripeEventId` unique (idempotence A-ORD-06).
- Un commis ou un gérant a au moins un `Store` ; un client n'en a aucun.

## 3.2 Classes participantes — « Passer une commande » (Roques, chap. 5)

Typologie : **dialogue** (interface), **contrôle** (logique applicative), **entité** (données persistantes).

```mermaid
classDiagram
    direction LR
    class PageCart {
        <<dialogue>>
        +choisirMagasin()
        +modifierQuantite()
        +payer()
    }
    class EcranPanierMobile {
        <<dialogue>>
    }
    class RouteurCommandes {
        <<contrôle>>
        +PUT /cart
        +POST /checkout
        +POST /webhooks/stripe
    }
    class ServiceCommandes {
        <<contrôle>>
        +checkout(user, code)
        +handleStripeEvent(event)
        +expireOrder(id)
    }
    class ServicePrix {
        <<contrôle>>
        +computeTotals(items, code)
    }
    class ServiceStocks {
        <<contrôle>>
        +lockRows(store, ids)
        +reserve()
        +commitSale()
        +release()
    }
    class Cart {
        <<entité>>
    }
    class Order {
        <<entité>>
    }
    class Inventory {
        <<entité>>
    }
    class PaymentEvent {
        <<entité>>
    }
    PageCart --> RouteurCommandes
    EcranPanierMobile --> RouteurCommandes
    RouteurCommandes --> ServiceCommandes
    ServiceCommandes --> ServicePrix
    ServiceCommandes --> ServiceStocks
    ServiceCommandes --> Cart
    ServiceCommandes --> Order
    ServiceCommandes --> PaymentEvent
    ServiceStocks --> Inventory
```

Règle respectée (ENF-11) : les **dialogues** ne parlent qu'aux **contrôles** ; aucune logique d'affaires dans les
routeurs ou les vues — elle vit dans `app/services`.

## 3.3 Classes participantes — « Valider une cueillette »

```mermaid
classDiagram
    direction LR
    class PickupView {
        <<dialogue>>
        champ de lecture QR
    }
    class PickupViewModel {
        <<contrôle client>>
        +ValidateTokenAsync()
        +ValidateManualAsync()
    }
    class StaffApi {
        <<contrôle client>>
    }
    class RouteurPersonnel {
        <<contrôle>>
        +POST /staff/pickups/validate
    }
    class ServicePickup {
        <<contrôle>>
        +issue(order)
        +parse(token)
    }
    class ServiceCommandes {
        <<contrôle>>
        +validatePickup()
    }
    class Order {
        <<entité>>
    }
    PickupView --> PickupViewModel
    PickupViewModel --> StaffApi
    StaffApi ..> RouteurPersonnel : HTTPS JSON
    RouteurPersonnel --> ServiceCommandes
    ServiceCommandes --> ServicePickup
    ServiceCommandes --> Order
```
