# Dictionnaire de données (généré depuis les modèles SQLAlchemy)

Montants en cents (entiers). Horodatages `timestamptz` (UTC). La table `document_chunks` (vecteurs pgvector) est créée par la migration 0001.

## `adjustment_requests`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| product_id | INTEGER | non | FK → products.id |
| store_id | INTEGER | non | FK → stores.id |
| delta | INTEGER | non |  |
| reason | VARCHAR(255) | non |  |
| status | VARCHAR(10) | non |  |
| requested_by | UUID | non | FK → users.id |
| decided_by | UUID | oui | FK → users.id |
| created_at | DATETIME | non |  |
| decided_at | DATETIME | oui |  |

- CHECK `ck_adjreq_status` : `status IN ('pending','approved','rejected')`

## `audit_logs`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | BIGINT | non | PK |
| actor_id | UUID | oui | FK → users.id |
| action | VARCHAR(60) | non |  |
| entity | VARCHAR(60) | non |  |
| entity_id | VARCHAR(80) | oui |  |
| before | JSONB | oui |  |
| after | JSONB | oui |  |
| ip | INET | oui |  |
| created_at | DATETIME | non |  |

## `cart_items`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| cart_id | INTEGER | non | FK → carts.id |
| product_id | INTEGER | non | FK → products.id |
| quantity | INTEGER | non |  |

- CHECK `ck_cart_items_qty` : `quantity BETWEEN 1 AND 20`

## `carts`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| user_id | UUID | non | FK → users.id, UNIQUE |
| store_id | INTEGER | oui | FK → stores.id |
| updated_at | DATETIME | non |  |

## `categories`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| parent_id | INTEGER | oui | FK → categories.id |
| name_fr | VARCHAR(120) | non |  |
| name_en | VARCHAR(120) | non |  |
| slug | VARCHAR(120) | non | UNIQUE |

## `chat_feedback`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| message_id | INTEGER | non | FK → chat_messages.id, UNIQUE |
| rating | INTEGER | non |  |
| created_at | DATETIME | non |  |

- CHECK `ck_chat_feedback_rating` : `rating IN (-1, 1)`

## `chat_messages`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| session_id | UUID | non | FK → chat_sessions.id |
| role | VARCHAR(10) | non |  |
| content | TEXT | non |  |
| sources | JSONB | non |  |
| refused | BOOLEAN | non |  |
| latency_ms | INTEGER | oui |  |
| created_at | DATETIME | non |  |

- CHECK `ck_chat_role` : `role IN ('user','assistant')`

## `chat_sessions`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | UUID | non | PK |
| user_id | UUID | oui | FK → users.id |
| language | VARCHAR(2) | non |  |
| created_at | DATETIME | non |  |

## `consents`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| user_id | UUID | non | FK → users.id |
| type | VARCHAR(20) | non |  |
| version | VARCHAR(20) | non |  |
| granted_at | DATETIME | non |  |
| revoked_at | DATETIME | oui |  |

- CHECK `ck_consents_type` : `type IN ('privacy','marketing','cookies')`

## `email_verification_tokens`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| user_id | UUID | non | FK → users.id |
| token_hash | VARCHAR(64) | non | UNIQUE |
| expires_at | DATETIME | non |  |
| used_at | DATETIME | oui |  |

## `inventory`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| product_id | INTEGER | non | PK, FK → products.id |
| store_id | INTEGER | non | PK, FK → stores.id |
| on_hand | INTEGER | non |  |
| reserved | INTEGER | non |  |
| reorder_threshold | INTEGER | non |  |
| version | INTEGER | non |  |

- CHECK `ck_inventory_quantities` : `on_hand >= 0 AND reserved >= 0 AND reserved <= on_hand`

## `kb_documents`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| slug | VARCHAR(120) | non | UNIQUE |
| title | VARCHAR(200) | non |  |
| language | VARCHAR(2) | non |  |
| category | VARCHAR(40) | non |  |
| source | VARCHAR(255) | non |  |
| version | VARCHAR(20) | non |  |
| hash | VARCHAR(64) | non |  |
| updated_at | DATETIME | non |  |

## `order_items`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| order_id | UUID | non | FK → orders.id |
| product_id | INTEGER | non | FK → products.id |
| quantity | INTEGER | non |  |
| unit_price_cents | INTEGER | non |  |
| product_name_snapshot | VARCHAR(200) | non |  |
| sku_snapshot | VARCHAR(40) | non |  |
| prepared | BOOLEAN | non |  |

- CHECK `ck_order_items_qty` : `quantity BETWEEN 1 AND 20`

## `order_status_history`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| order_id | UUID | non | FK → orders.id |
| from_status | VARCHAR(20) | oui |  |
| to_status | VARCHAR(20) | non |  |
| actor_id | UUID | oui | FK → users.id |
| note | VARCHAR(255) | oui |  |
| created_at | DATETIME | non |  |

## `orders`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | UUID | non | PK |
| number | VARCHAR(20) | non | UNIQUE |
| user_id | UUID | non | FK → users.id |
| store_id | INTEGER | non | FK → stores.id |
| status | VARCHAR(20) | non |  |
| subtotal_cents | INTEGER | non |  |
| discount_cents | INTEGER | non |  |
| gst_cents | INTEGER | non |  |
| qst_cents | INTEGER | non |  |
| total_cents | INTEGER | non |  |
| gst_rate_per_100000 | INTEGER | non |  |
| qst_rate_per_100000 | INTEGER | non |  |
| promo_code_id | INTEGER | oui | FK → promo_codes.id |
| stripe_checkout_session_id | VARCHAR(255) | oui | UNIQUE |
| stripe_payment_intent_id | VARCHAR(255) | oui |  |
| reservation_expires_at | DATETIME | oui |  |
| pickup_nonce | VARCHAR(64) | oui |  |
| pickup_expires_at | DATETIME | oui |  |
| pickup_token_hash | VARCHAR(64) | oui |  |
| picked_up_by | UUID | oui | FK → users.id |
| ready_at | DATETIME | oui |  |
| picked_up_at | DATETIME | oui |  |
| created_at | DATETIME | non |  |
| customer_last_name | VARCHAR(100) | oui |  |

- CHECK `ck_orders_total` : `total_cents = subtotal_cents - discount_cents + gst_cents + qst_cents`

- CHECK `ck_orders_status` : `status IN ('pending_payment','paid','preparing','ready_for_pickup','picked_up','cancelled','refunded','expired')`

## `password_reset_tokens`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| user_id | UUID | non | FK → users.id |
| token_hash | VARCHAR(64) | non | UNIQUE |
| expires_at | DATETIME | non |  |
| used_at | DATETIME | oui |  |

## `payment_events`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | BIGINT | non | PK |
| stripe_event_id | VARCHAR(255) | non | UNIQUE |
| type | VARCHAR(100) | non |  |
| payload | JSONB | non |  |
| processed_at | DATETIME | non |  |

## `product_images`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| product_id | INTEGER | non | FK → products.id |
| url | VARCHAR(500) | non |  |
| alt_fr | VARCHAR(200) | non |  |
| alt_en | VARCHAR(200) | non |  |
| position | INTEGER | non |  |

## `products`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| sku | VARCHAR(40) | non | UNIQUE |
| name_fr | VARCHAR(200) | non |  |
| name_en | VARCHAR(200) | non |  |
| description_fr | TEXT | non |  |
| description_en | TEXT | non |  |
| brand | VARCHAR(80) | non |  |
| category_id | INTEGER | non | FK → categories.id |
| price_cents | INTEGER | non |  |
| specs | JSONB | non |  |
| is_active | BOOLEAN | non |  |
| created_at | DATETIME | non |  |
| search_vector | TSVECTOR | oui | colonne générée |

- CHECK `ck_products_price` : `price_cents >= 0`

## `promo_codes`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| code | CITEXT | non | UNIQUE |
| promotion_id | INTEGER | non | FK → promotions.id |
| max_uses | INTEGER | non |  |
| used_count | INTEGER | non |  |
| metadata_json | JSONB | non |  |

- CHECK `ck_promo_codes_uses` : `used_count <= max_uses`

## `promotions`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| name | VARCHAR(120) | non |  |
| type | VARCHAR(10) | non |  |
| value | INTEGER | non |  |
| scope | VARCHAR(10) | non |  |
| product_id | INTEGER | oui | FK → products.id |
| category_id | INTEGER | oui | FK → categories.id |
| starts_at | DATETIME | non |  |
| ends_at | DATETIME | non |  |
| is_active | BOOLEAN | non |  |

- CHECK `ck_promotions_value` : `value > 0`

- CHECK `ck_promotions_scope` : `scope IN ('product','category','order')`

- CHECK `ck_promotions_type` : `type IN ('percent','fixed')`

## `refresh_tokens`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| user_id | UUID | non | FK → users.id |
| token_hash | VARCHAR(64) | non | UNIQUE |
| mfa | BOOLEAN | non |  |
| expires_at | DATETIME | non |  |
| revoked_at | DATETIME | oui |  |
| created_at | DATETIME | non |  |

## `reviews`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| product_id | INTEGER | non | FK → products.id |
| user_id | UUID | non | FK → users.id |
| rating | INTEGER | non |  |
| comment | TEXT | non |  |
| status | VARCHAR(10) | non |  |
| created_at | DATETIME | non |  |

- CHECK `ck_reviews_status` : `status IN ('pending','approved','rejected')`

- CHECK `ck_reviews_rating` : `rating BETWEEN 1 AND 5`

## `staff_assignments`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| user_id | UUID | non | PK, FK → users.id |
| store_id | INTEGER | non | PK, FK → stores.id |

## `stock_movements`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| product_id | INTEGER | non | FK → products.id |
| store_id | INTEGER | non | FK → stores.id |
| type | VARCHAR(20) | non |  |
| quantity | INTEGER | non |  |
| reason | VARCHAR(255) | oui |  |
| actor_id | UUID | oui | FK → users.id |
| order_id | UUID | oui | FK → orders.id |
| created_at | DATETIME | non |  |

- CHECK `ck_movements_type` : `type IN ('sale','reservation','release','reception','adjustment','return','transfer')`

## `stores`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | INTEGER | non | PK |
| code | VARCHAR(10) | non | UNIQUE |
| name | VARCHAR(120) | non |  |
| address | VARCHAR(255) | non |  |
| phone | VARCHAR(30) | non |  |
| opening_hours | JSONB | non |  |

## `users`

| Colonne | Type | Null | Clé / contrainte |
|---|---|---|---|
| id | UUID | non | PK |
| email | CITEXT | non | UNIQUE |
| password_hash | VARCHAR(255) | non |  |
| role | VARCHAR(20) | non |  |
| first_name | VARCHAR(100) | oui |  |
| last_name | VARCHAR(100) | oui |  |
| language | VARCHAR(2) | non |  |
| email_verified_at | DATETIME | oui |  |
| mfa_secret | VARCHAR(500) | oui |  |
| mfa_enabled | BOOLEAN | non |  |
| marketing_opt_in | BOOLEAN | non |  |
| is_active | BOOLEAN | non |  |
| failed_login_count | INTEGER | non |  |
| locked_until | DATETIME | oui |  |
| last_login_at | DATETIME | oui |  |
| anonymized_at | DATETIME | oui |  |
| created_at | DATETIME | non |  |

- CHECK `ck_users_language` : `language IN ('fr','en')`

- CHECK `ck_users_role` : `role IN ('client','clerk','manager','admin')`
