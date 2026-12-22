# CampusTrade – Product Requirements Document (VALIDATED v1.1)

* **Project:** CampusTrade – A Searchable Marketplace for FAST Students
* **Group:** Taham Rahim, Abdullah Samra, M. Attique – Section SE C
* **Client:** Shehryar Atif (FAST student)
* **Status:** v1.0 was validated in Deliverable 2 (Decision Log D1–D22, Validation Log F1–F13). v1.1 adds the two changes requested by the TA (Ms. Maryam Farooq, email of 7 Nov 2026): CR-1 simulated purchase flow and CR-2 refund/expiry and Dispute boundary. The new decisions are recorded as D23–D30 in Section 13 and were confirmed by the client (Shehryar Atif) and the TA on 10 Nov 2026 (approved with no modifications).

---

## 1. Purpose and Scope

CampusTrade is a website where FAST students post used items for sale, search for items that are genuinely still available, and complete purchases using a held (simulated) payment. This document specifies **what** the system must do. It does not specify **how** it is built.

---

## 2. Problem and Intent

* **Problem:** FAST students buy and sell used items (books, calculators, hostel items, laptops) in WhatsApp and Facebook groups. Posts cannot be searched or filtered, posts are buried, and sold posts are never removed, so buyers waste time scrolling through outdated messages. Buyers also find it hard to trust the other person.
* **User need:** A FAST student who buys or sells used items needs to find items that are genuinely still available and to deal with other students safely, without scrolling through outdated messages.
* **User goals:**
  * **UG-1:** Find a specific item quickly.
  * **UG-2:** Know whether an item is still available.
  * **UG-3:** Sell an item without the post getting buried or going stale.
  * **UG-4:** Deal with other FAST students safely.
* **Product intent:** A FAST-students-only website where every Listing is searchable, expires automatically after 14 days unless the Seller renews it, and can be bought through a simulated escrow that releases payment only after the Buyer confirms receipt.

---

## 3. Goals and Non-Goals

### Goals
* **G-1:** Buyers can search Active Listings by keyword and Category. *(UG-1)*
* **G-2:** Only Active Listings appear in search; stale Listings leave automatically. *(UG-2, UG-3)*
* **G-3:** Sellers can publish a Listing with consistent, structured details. *(UG-3)*
* **G-4:** Buyers and Sellers can talk in the system and complete a Deal using a simulated escrow. *(UG-4)*
* **G-5:** Users can report problems and an Admin can resolve them. *(UG-4)*

### Non-goals (this version)
* Seller ratings, reviews, or verified-seller badges
* Saved searches, wishlists, price-drop or new-item alerts
* Bundle listings and price guidance (typical price ranges)
* Real money movement, payment gateway, courier, or any paid third-party service
* Native mobile app or browser extension
* Automatic posting to WhatsApp or Facebook
* Offer / counter-offer system (price is fixed)
* Condition or price filters in search
* Guest (not logged in) browsing
* In-app or push notifications (email only)

---

## 4. Glossary (Ubiquitous Language)

| Term | Agreed meaning |
| :--- | :--- |
| **Visitor** | A person who is not logged in. A Visitor can only register, verify their email, log in, or reset a password. |
| **User** | A Visitor who has registered with a FAST email address, verified it, and logged in. |
| **Seller** | A User acting as the owner of a Listing. The same account can also be a Buyer. |
| **Buyer** | A User who views, messages about, or buys a Listing. |
| **Admin** | A User with moderation powers: resolve Disputes, handle Reports, remove Listings, suspend or ban Users. |
| **Listing** | A post offering one used item for sale, with title, description, Category, Condition, price and at least one photo. |
| **Category** | One of: Books, Electronics, Hostel, Other. |
| **Condition** | One of: New, Like New, Used, Needs Repair. |
| **Active** | Listing status: visible in search and open for purchase. |
| **In Hold** | Listing status: a Deal on the Listing is in Hold; the Listing is hidden from search and cannot be bought, edited, withdrawn or marked Sold by the Seller. If the Deal is Refunded the Listing goes back to Active; if it is Released the Listing becomes Sold. |
| **Expired** | Listing status: 14 days passed without renewal; hidden from search; Seller may Relist. |
| **Sold** | Listing status: the item has been sold; hidden from search. |
| **Withdrawn** | Listing status: the Seller removed the Listing. |
| **Removed** | Listing status: an Admin removed the Listing. |
| **Renew** | Seller action that restarts the 14-day period of an Active Listing. |
| **Relist** | Seller action that makes an Expired Listing Active again. |
| **Reminder** | Email sent to the Seller before a Listing expires. |
| **Simulated balance** | A PKR amount of test money that belongs to a User, split into an available part and a held part. It is not real money and cannot be withdrawn or bought. |
| **Escrow** | Simulated holding of the Buyer’s payment (no real money moves): the Hold amount moves from the Buyer’s available balance to the Buyer’s held balance. |
| **Deal** | One purchase of a Listing by a Buyer through Escrow. |
| **Hold** | Deal state: the Buyer’s payment is held and not yet given to the Seller. (The Listing of that Deal has the status In Hold.) |
| **Release** | Deal state: the held payment is given to the Seller. |
| **Refund** | Deal state: the held payment is returned to the Buyer’s available balance. A Refund happens either because the Seller declined the Deal or because an Admin decided Refund. |
| **Decline** | Seller action on a Deal in Hold (before any Dispute is raised) that cancels the Deal and Refunds the Buyer. |
| **Remaining period** | The time left before expiry at the moment a Deal’s Hold started. |
| **Dispute** | A complaint raised on a Deal in Hold, resolved by an Admin. |
| **Auto-release** | The system Releases a Deal in Hold to the Seller at the Auto-release time (exactly $7 \times 24$ hours after the Hold started), if the Buyer has not confirmed receipt and no Dispute was raised before that time. |
| **Report** | A complaint a User raises about a Listing. |

> **Terms intentionally not used:** “inactive” (use *Expired*), “available” (use *Active*), “ad/post/item” for a Listing (use *Listing*), “frozen” (use *Hold*), “payment” alone for escrow (use *Escrow* or *Hold*).

---

## 5. Functional Requirements

| ID | Requirement |
| :--- | :--- |
| **FR-01** | The system shall allow a Visitor to register with a FAST email address, verify it through a link sent by email, log in, and reset a forgotten password through an emailed link. |
| **FR-02** | The system shall allow a Seller to create a Listing with title, description, Category, Condition, price and at least one photo. |
| **FR-03** | The system shall allow a Seller to edit or withdraw their own Listing, except while the Listing is In Hold. |
| **FR-04** | The system shall allow a User to search Active Listings by keyword (matched against title, description and Category), filter them by Category, and open a Listing’s details through a shareable link. |
| **FR-05** | The system shall automatically mark an Active Listing as Expired 14 days after it was posted (or last renewed or relisted) and hide it from search; expiry is paused while the Listing is In Hold. When a Deal ends in Refund, the Listing returns to Active and its expiry resumes with the Remaining period, but never with less than 3 days left. |
| **FR-06** | The system shall email a Reminder to the Seller before a Listing expires and allow the Seller to Renew an Active Listing or Relist an Expired Listing. **Built in S11 (ADR-009).** |
| **FR-07** | The system shall allow a Seller to mark their own Active Listing as Sold. |
| **FR-08** | The system shall allow a Buyer and a Seller to exchange messages inside the system about a Listing. **Built in S11 (ADR-009).** |
| **FR-09** | The system shall allow a Buyer to start a Deal for an Active Listing that belongs to another User by choosing “buy” and confirming the price. The system shall place the price on Hold by moving it from the Buyer’s available simulated balance to the Buyer’s held balance, and set the Listing to In Hold. If the available balance is lower than the price, the Deal is not started. |
| **FR-10** | The system shall allow a Buyer to confirm receipt of the item, which Releases the held payment to the Seller and marks the Listing as Sold; if the Buyer does not confirm and no Dispute was raised before the Auto-release time, the system shall Auto-release the Deal exactly 7 days after the Hold started. The system shall email the Buyer 1 day before the Auto-release time. **Built in S11 (ADR-009).** |
| **FR-11** | The system shall allow a Buyer or Seller to raise a Dispute on a Deal in Hold up to, but not including, the Auto-release time, and allow an Admin to resolve it by Release or Refund. A Dispute request received at or after the Auto-release time is refused because the Deal is Released. **Built in S11 (ADR-009).** |
| **FR-12** | The system shall allow a User to Report a Listing. **Built in S11 (ADR-009).** |
| **FR-13** | The system shall allow an Admin to review Reports, remove Listings, and suspend or ban Users; the Listings of a suspended or banned User are hidden from search and each of their Deals in Hold is passed to an Admin to Release or Refund. **Built in S11 (ADR-009).** |
| **FR-14** | The system shall send email notifications to Users for key events: Reminder, new message, Deal status change (including Seller decline and the Buyer’s Auto-release warning), Dispute outcome, and Report outcome. |
| **FR-15** | The system shall give every User a simulated balance (PKR) when their email is verified, show the available and held amounts to that User, and allow the User to add test funds to the available balance. |
| **FR-16** | The system shall allow the Seller of a Listing In Hold to Decline the Deal while no Dispute is open, which Refunds the Buyer and returns the Listing to Active. **Built in S11 (ADR-009).** |

---

## 6. Non-Functional Requirements

| ID | Category | Requirement |
| :--- | :--- | :--- |
| **NFR-01** | Security & Privacy | Only Users may view any page other than registration, email verification, login and password reset; a User may edit or withdraw only their own Listings; Admin functions are available only to Admin accounts. |
| **NFR-02** | Usability | In a usability test, each of at least 3 first-time FAST students, given no help or instructions beyond the on-screen text, shall register (email verification time excluded) and post a Listing within 5 minutes. |
| **NFR-03** | Performance | With 1,000 Active Listings stored and one User searching on an ordinary broadband connection, search results shall display within 2 seconds. |
| **NFR-04** | Reliability & Compatibility | A Deal status change shall never be lost or left half-applied when the page is refreshed during the action or the server is restarted during the action, and this includes the movement of simulated balance and the change of the Listing status that belong to it (the total of all available and held balances shall not change because of a Deal); the website shall work on the latest versions of Chrome and Safari on both a phone-sized and a desktop-sized screen. |

---

## 7. Business Rules

| ID | Rule |
| :--- | :--- |
| **BR-01** | An account can be created only with a FAST email address, and it can be used only after the email is verified. |
| **BR-02** | One account can both sell and buy. |
| **BR-03** | A Listing must have title, description, Category, Condition, price (in PKR) and 1 to 5 photos, each JPG or PNG and at most 5 MB. |
| **BR-04** | The price of a Listing is fixed; there is no offer or counter-offer. |
| **BR-05** | Category is one of Books, Electronics, Hostel, Other. Condition is one of New, Like New, Used, Needs Repair. |
| **BR-06** | A Listing expires 14 days after it is posted, renewed or relisted. |
| **BR-07** | The 14-day expiry is paused while the Listing is In Hold. The time left at the start of the Hold (Remaining period) is kept. |
| **BR-08** | An Expired Listing is hidden from search and may be relisted by its Seller. |
| **BR-09** | Only Active Listings appear in search results; a Listing In Hold is not Active. |
| **BR-10** | A Listing becomes Sold when the Seller marks it Sold or when a Deal on it is Released. |
| **BR-11** | Held payment is Released only when the Buyer confirms receipt, by Auto-release, or when an Admin decides Release. It is Refunded only when the Seller Declines or when an Admin decides Refund. |
| **BR-12** | Only an Admin can remove a Listing, suspend or ban a User, or resolve a Dispute. |
| **BR-13** | Notifications are sent by email only. |
| **BR-14** | Every page except registration, email verification, login and password reset requires login; there is no guest browsing. |
| **BR-15** | A User cannot start a Deal on their own Listing. |
| **BR-16** | Only one Deal can be in Hold on a Listing at a time. |
| **BR-17** | A Dispute on a Deal stops its Auto-release. |
| **BR-18** | Admin accounts are created directly by the development team; there is no self-registration as Admin. |
| **BR-19** | Listings of a suspended or banned User are hidden from search; their Deals in Hold are decided by an Admin. If such a Deal is Refunded, its Listing does not go back to Active; it stays hidden. |
| **BR-20** | Every verified account gets a simulated balance of PKR 100,000. A User may add more test funds at any time. Simulated balance has no real value and can never be withdrawn or paid out. |
| **BR-21** | Starting a Deal moves exactly the Listing price from the Buyer’s available balance to the Buyer’s held balance. Release moves it to the Seller’s available balance. Refund moves it back to the Buyer’s available balance. No balance may become negative, and no Deal creates or destroys simulated money. |
| **BR-22** | Only the Seller of the Listing may Decline, only while the Deal is in Hold and no Dispute is open, and a reason is required. A Decline is a Refund (reason “declined by Seller”) and the Listing returns to Active. A Dispute stops Decline, so an Admin decides. |
| **BR-23** | When a Deal ends in Refund (Decline or Admin decision) and the Listing returns to Active, the new expiry is the time of the Refund plus the Remaining period, but at least 3 days after the Refund. The expiry is not restarted at 14 days. |
| **BR-24** | The Auto-release time is the start of the Hold plus exactly $7 \times 24$ hours. A Dispute is accepted only if it is received before that time. A request received at that exact time or later is refused, even if the scheduled job has not run yet; the Deal is then Released. After Release or Refund no Dispute is possible. |
| **BR-25** | The Buyer is emailed 1 day before the Auto-release time, unless a Dispute is open or the Deal is already settled. |
| **BR-26** | A Dispute that is open has no time limit of its own; it stays open until an Admin decides Release or Refund. |

---

## 8. Constraints

| ID | Constraint |
| :--- | :--- |
| **C-01** | The product is a website (client’s choice from website, mobile app, web extension). |
| **C-02** | Escrow is simulated: no real money, payment gateway, courier or paid third-party service. |
| **C-03** | The product does not depend on FAST administration, FAST systems, WhatsApp or Facebook. |
| **C-04** | The product is built by the 3-member group within the semester. |

---

## 9. Main Flows and Edge Cases

> Edge-case behaviour marked `[OQ-xx]` is undecided and listed in Open Questions.

* **FR-01 Register and log in**
  * **Trigger:** Visitor opens the site. **Actors:** Visitor.
  * **Normal:** Enters FAST email and password $\rightarrow$ system sends a verification link $\rightarrow$ Visitor verifies $\rightarrow$ account is active $\rightarrow$ Visitor logs in. **Outcome:** Logged-in User.
  * **Edge:** Non-FAST email $\rightarrow$ rejected with message (BR-01). Email already registered $\rightarrow$ rejected. Unverified email $\rightarrow$ login refused until verified. Forgot password $\rightarrow$ emailed reset link. Banned or suspended User $\rightarrow$ login refused. Accepted FAST email domains `[OQ-01]`.
* **FR-02 Create Listing**
  * **Trigger:** Seller chooses “post an item”. **Actors:** Seller.
  * **Normal:** Fills mandatory fields, uploads photo(s) $\rightarrow$ system saves $\rightarrow$ Listing is Active with a 14-day expiry. **Outcome:** Active Listing searchable.
  * **Edge:** A missing mandatory field $\rightarrow$ not saved, field highlighted. Zero photos, more than 5 photos, a non-JPG/PNG file, or a file over 5 MB $\rightarrow$ rejected (BR-03).
* **FR-03 Edit or withdraw**
  * **Trigger:** Seller opens own Listing.
  * **Normal:** Edits fields or withdraws $\rightarrow$ system saves; withdrawn Listing is hidden. **Outcome:** Updated or Withdrawn Listing.
  * **Edge:** Another User cannot edit (NFR-01). Listing In Hold cannot be edited or withdrawn (FR-03).
* **FR-04 Search, filter, open details**
  * **Trigger:** User enters keyword or picks Category.
  * **Normal:** System shows matching Active Listings $\rightarrow$ User opens one $\rightarrow$ details and shareable link shown. **Outcome:** User finds the Listing.
  * **Edge:** No match $\rightarrow$ “no results” message. Opening a link to an Expired, Sold, Withdrawn or Removed Listing $\rightarrow$ “no longer available” message (BR-09). Link opened while logged out $\rightarrow$ login first, then shown (BR-14).
* **FR-05 Auto-expire**
  * **Trigger:** 14 days pass. **Actors:** System.
  * **Normal:** Listing status $\rightarrow$ Expired, hidden. **Outcome:** Stale Listings leave search.
  * **Edge:** Listing In Hold $\rightarrow$ expiry paused (BR-07); on Release $\rightarrow$ Sold; on Refund $\rightarrow$ Listing returns to Active and expiry resumes with the Remaining period, at least 3 days (BR-23). *Example:* Hold starts with 9 days left, Refund 3 days later $\rightarrow$ 9 days from the Refund; Hold starts with 1 day left $\rightarrow$ 3 days from the Refund.
* **FR-06 Reminder, Renew, Relist**
  * **Trigger:** Reminder time before expiry.
  * **Normal:** Email sent $\rightarrow$ Seller clicks Renew $\rightarrow$ new 14 days. Expired: Seller Relists $\rightarrow$ Active, new 14 days. **Outcome:** Listing kept alive.
  * **Edge:** Seller ignores Reminder $\rightarrow$ Listing expires. Reminder timing and limits `[OQ-07]`.
* **FR-07 Mark Sold**
  * **Trigger:** Seller sells outside or inside the system.
  * **Normal:** Seller marks Sold $\rightarrow$ hidden from search.
  * **Edge:** Listing In Hold cannot be marked Sold by the Seller.
* **FR-08 Messaging**
  * **Trigger:** Buyer opens “message seller”.
  * **Normal:** Messages exchanged in a thread tied to the Listing; recipient is emailed (FR-14).
  * **Edge:** Banned User cannot send. Messaging after Sold or Expired `[OQ-12]`.
* **FR-09 Start Deal (Hold)**
  * **Trigger:** Buyer chooses “buy”. **Actors:** Buyer, Seller.
  * **Normal:** Buyer sees the price and available balance $\rightarrow$ confirms $\rightarrow$ system moves the price from available to held balance (BR-21) $\rightarrow$ Deal is in Hold, Listing becomes In Hold and leaves search $\rightarrow$ Seller emailed $\rightarrow$ Seller and Buyer arrange handover outside the system. The Seller may Decline (FR-16) while the Deal is in Hold. **Outcome:** Deal in Hold.
  * **Edge:** Buyer owns the Listing $\rightarrow$ refused (BR-15). Two Buyers at once $\rightarrow$ the first Deal wins; the second sees the Listing as no longer available (BR-16). Available balance lower than price $\rightarrow$ refused, nothing changes, Buyer is told to add test funds (FR-15). Any step fails half-way $\rightarrow$ no balance and no status changes (NFR-04).
* **FR-10 Confirm receipt**
  * **Trigger:** Buyer receives item.
  * **Normal:** Buyer confirms $\rightarrow$ Deal Release $\rightarrow$ Listing Sold $\rightarrow$ Seller notified. **Outcome:** Completed Deal.
  * **Edge:** Buyer is emailed 1 day before Auto-release (BR-25). Buyer never confirms and nobody raises a Dispute $\rightarrow$ Auto-release at $7 \times 24$ hours, Seller and Buyer emailed (BR-11). A Dispute raised before that time $\rightarrow$ no Auto-release (BR-17). A Dispute request at or after that time $\rightarrow$ refused, Deal is Released (BR-24).
* **FR-11 Dispute**
  * **Trigger:** Buyer cancels or Seller does not deliver.
  * **Normal:** Party raises Dispute with a reason $\rightarrow$ Admin reviews $\rightarrow$ Admin decides Release or Refund $\rightarrow$ both parties emailed.
  * **Edge:** Both parties raise Dispute $\rightarrow$ one Dispute per Deal. Dispute after Release or Refund $\rightarrow$ not allowed (BR-24). Dispute is allowed until the Auto-release time and refused from that moment (BR-24). Admin Refund $\rightarrow$ Buyer gets the held amount back and the Listing returns to Active with the BR-23 expiry (unless the Seller is suspended or banned, BR-19). Admin Release $\rightarrow$ Seller gets the amount, Listing Sold.
* **FR-12 Report Listing**
  * **Trigger:** User sees a fake or inappropriate Listing.
  * **Normal:** Chooses Report, gives a reason $\rightarrow$ Report saved for Admin.
  * **Edge:** Same User reporting the same Listing again $\rightarrow$ one open Report per User per Listing `[OQ-06]`.
* **FR-13 Admin moderation**
  * **Trigger:** Admin opens Reports.
  * **Normal:** Reviews Report $\rightarrow$ removes Listing or dismisses $\rightarrow$ may suspend or ban the Seller $\rightarrow$ reporter and Seller emailed.
  * **Edge:** Suspended or banned User $\rightarrow$ Listings hidden, Deals in Hold passed to an Admin (BR-19). Non-Admin tries an Admin action $\rightarrow$ refused (NFR-01, BR-18). Length of a suspension and reinstatement `[OQ-15]`.
* **FR-14 Email notifications**
  * **Trigger:** A key event.
  * **Normal:** System emails the affected User.
  * **Edge:** Email fails to send $\rightarrow$ event still takes effect; failure recorded.
* **FR-15 Simulated balance**
  * **Trigger:** Account verified, or User opens “add test funds”. **Actors:** User.
  * **Normal:** Verification $\rightarrow$ balance PKR 100,000 available, 0 held $\rightarrow$ User can add test funds $\rightarrow$ available balance rises. **Outcome:** User can fund a Hold.
  * **Edge:** Amount of zero or less, or not a whole number $\rightarrow$ rejected. No screen offers withdrawal or any real payment (C-02).
* **FR-16 Seller declines a Deal**
  * **Trigger:** Seller opens a Deal in Hold on their Listing and chooses “decline”. **Actors:** Seller, Buyer.
  * **Normal:** Seller enters a reason $\rightarrow$ Deal is Refunded (reason: declined by Seller) $\rightarrow$ held amount returns to Buyer’s available balance $\rightarrow$ Listing returns to Active with the BR-23 expiry $\rightarrow$ Buyer emailed. **Outcome:** Refunded Deal, Active Listing.
  * **Edge:** Dispute already open $\rightarrow$ refused, Admin decides (BR-22). Someone other than the Seller $\rightarrow$ refused (NFR-01). Deal already Released or Refunded (for example Auto-release happened first) $\rightarrow$ refused. Reason left empty $\rightarrow$ refused.

---

## 10. Acceptance Criteria

| ID | Linked | Criterion |
| :--- | :--- | :--- |
| **AC-01a** | FR-01, BR-01 | Given a valid FAST email, when a person registers, then an account is created and they can log in. |
| **AC-01b** | FR-01, BR-01 | Given a non-FAST email, when a person registers, then registration is rejected with a message. |
| **AC-01c** | FR-01 | Given a banned User, when they try to log in, then login is refused. |
| **AC-01d** | FR-01, BR-01 | Given a new account with an unverified email, when the Visitor tries to log in, then login is refused until the emailed link is used. |
| **AC-01e** | FR-01 | Given a registered email, when the Visitor requests a password reset and uses the emailed link, then they can log in with the new password and not with the old one. |
| **AC-02a** | FR-02, BR-03 | Given all mandatory fields filled with one photo, when the Seller submits, then an Active Listing is created with an expiry 14 days ahead. |
| **AC-02b** | FR-02, BR-03 | Given any mandatory field is missing, when the Seller submits, then no Listing is created and the missing field is shown. |
| **AC-02c** | FR-02, BR-03 | Given 0 photos, 6 photos, a non-JPG/PNG file, or a file over 5 MB, when the Seller submits, then the Listing is not created and the reason is shown. |
| **AC-03a** | FR-03, NFR-01 | Given a Seller’s own Listing, when they edit its price, then the new price shows on the Listing. |
| **AC-03b** | FR-03, NFR-01 | Given another User’s Listing, when a User tries to edit or withdraw it, then the action is refused. |
| **AC-03c** | FR-03 | Given a Listing In Hold, when its Seller tries to edit or withdraw it, then the action is refused and the Listing is unchanged. |
| **AC-04a** | FR-04, BR-09 | Given Active and non-Active Listings, and the word “calculator” appearing in one Listing’s title only, another’s description only, and another’s Category name only, when a User searches “calculator”, then exactly the matching Active Listings are shown and no non-Active Listing is shown. |
| **AC-04b** | FR-04, BR-05 | Given Listings in several Categories, when a User filters by Electronics, then only Electronics Listings are shown. |
| **AC-05a** | FR-05, BR-06 | Given an Active Listing posted 14 days ago with no Deal in Hold, when the expiry check runs, then its status is Expired and it is absent from search. |
| **AC-05b** | FR-05, BR-07 | Given a Listing In Hold on day 14, when the expiry check runs, then it does not become Expired and it stays out of search. |
| **AC-05c** | FR-05, BR-23 | Given a Listing with 9 days left when its Deal started, when the Deal is Refunded 3 days later, then the Listing is Active and expires 9 days after the Refund (not 14). |
| **AC-05d** | FR-05, BR-23 | Given a Listing with 1 day left when its Deal started, when the Deal is Refunded, then the Listing is Active and expires 3 days after the Refund. |
| **AC-06a** | FR-06, BR-13 | Given an Active Listing close to expiry, when the Reminder time arrives, then the Seller receives an email. |
| **AC-06b** | FR-06, BR-06 | Given an Active Listing, when the Seller clicks Renew, then expiry moves to 14 days from that moment. |
| **AC-06c** | FR-06, BR-08 | Given an Expired Listing, when the Seller Relists it, then it is Active and visible in search again. |
| **AC-07a** | FR-07, BR-10 | Given an Active Listing without a Deal in Hold, when the Seller marks it Sold, then it disappears from search. |
| **AC-08a** | FR-08 | Given a Buyer messages a Seller about a Listing, when the Seller opens the thread, then the message is shown in the thread tied to that Listing. |
| **AC-09a** | FR-09, BR-11 | Given an Active Listing and a Buyer whose available balance is at least the price, when the Buyer starts a Deal, then the Deal is in Hold, the Listing is In Hold and the Seller is notified. |
| **AC-09b** | FR-09, C-02 | When a Deal is started, then no real money transaction takes place. |
| **AC-09c** | FR-09, BR-09, BR-16 | Given a Listing In Hold, when another Buyer searches or opens it, then it is not in search results and a second Deal cannot be started. |
| **AC-09d** | FR-09, BR-15 | Given a Seller’s own Active Listing, when the same User tries to start a Deal, then the action is refused. |
| **AC-09e** | FR-09, BR-21 | Given a Buyer with PKR 100,000 available and a Listing priced PKR 4,500, when the Deal starts, then the Buyer shows 95,500 available and 4,500 held, and the total of all balances is unchanged. |
| **AC-09f** | FR-09, BR-21 | Given a Buyer whose available balance is lower than the price, when the Buyer tries to start a Deal, then it is refused, the balance and the Listing are unchanged, and the Buyer is told to add test funds. |
| **AC-10a** | FR-10, BR-10, BR-11 | Given a Deal in Hold, when the Buyer confirms receipt, then the Deal is Released and the Listing is Sold. |
| **AC-10b** | FR-10, BR-11 | Given a Deal in Hold for less than $7 \times 24$ hours with no confirmation and no Dispute, then the payment is not Released. |
| **AC-10c** | FR-10, BR-11 | Given a Deal in Hold for 7 days with no confirmation and no Dispute, then it is Released automatically, the Listing becomes Sold and both parties are emailed. |
| **AC-10d** | FR-10, BR-17 | Given a Deal in Hold with an open Dispute, when 7 days pass, then it is not Auto-released. |
| **AC-10e** | FR-10, BR-25 | Given a Deal in Hold with no Dispute, when 6 days have passed, then the Buyer receives a warning email; given an open Dispute, then no such email is sent. |
| **AC-11a** | FR-11, BR-12 | Given a Deal in Hold, when the Buyer raises a Dispute and an Admin chooses Refund, then the Deal is Refunded and both parties are emailed. |
| **AC-11b** | FR-11, BR-12 | Given a non-Admin User, when they try to resolve a Dispute, then the action is refused. |
| **AC-11c** | FR-11, BR-24 | Given a Deal in Hold, when the Buyer raises a Dispute 1 second before the Auto-release time, then the Dispute is accepted and the Deal is not Auto-released. |
| **AC-11d** | FR-11, BR-24 | Given a Deal in Hold, when a Dispute is raised exactly at the Auto-release time or later (even if the scheduled job has not run yet), then it is refused, the Deal is Released and the Listing is Sold. |
| **AC-11e** | FR-11, BR-23 | Given a Dispute on a Deal where the Admin chooses Refund, then the Buyer’s held amount returns to available, the Listing is Active again with the BR-23 expiry, and both parties are emailed. |
| **AC-16a** | FR-16, BR-22 | Given a Deal in Hold with no Dispute, when the Seller Declines with a reason, then the Deal is Refunded, the Buyer’s full amount is available again, the Listing is Active and the Buyer is emailed. |
| **AC-16b** | FR-16, BR-22 | Given a Deal with an open Dispute, or a User who is not the Seller, when Decline is tried, then it is refused and the Deal is unchanged. |
| **AC-16c** | FR-16, BR-24 | Given a Deal that was Auto-released a moment before, when the Seller tries to Decline, then it is refused because the Deal is already Released. |
| **AC-15a** | FR-15, BR-20 | Given a newly verified account, then it has PKR 100,000 available and 0 held; when the User adds PKR 5,000 of test funds, then it has 105,000 available. |
| **AC-12a** | FR-12 | Given a Listing, when a User submits a Report with a reason, then the Report appears in the Admin’s list. |
| **AC-13a** | FR-13, BR-12 | Given a Report, when an Admin removes the Listing, then its status is Removed and it is absent from search. |
| **AC-13b** | FR-13, BR-12 | Given a User, when an Admin bans them, then that User cannot log in. |
| **AC-13c** | FR-13, BR-19 | Given a banned User with an Active Listing and a Deal in Hold, then the Listing is absent from search and the Deal appears in the Admin’s list to Release or Refund. |
| **AC-13d** | FR-13, BR-18 | Given a non-Admin account, when it tries to open any Admin function, then access is refused. |
| **AC-14a** | FR-14, BR-13 | Given a new message, Deal status change (including Decline), Dispute outcome or Report outcome, then the affected User receives an email. |
| **AC-NFR01** | NFR-01, BR-14 | Given a Visitor, when they open any page other than registration, email verification, login or password reset, then they are sent to login. |
| **AC-NFR02** | NFR-02 | Given 3 first-time FAST students with no help, when each registers and posts a Listing, then each finishes within 5 minutes (email verification time excluded). |
| **AC-NFR03** | NFR-03 | Given 1,000 Active Listings and one User on an ordinary broadband connection, when the User searches 10 times, then every result list appears within 2 seconds. |
| **AC-NFR04a** | NFR-04 | Given a Deal status change in progress (start, confirm, Decline, Dispute, Admin decision or Auto-release), when the page is refreshed or the server is restarted during the action, then the Deal, the balances and the Listing status are either all changed or all unchanged. |
| **AC-NFR04b** | NFR-04 | Given the latest Chrome and Safari on a phone-sized and a desktop-sized screen, when the main flows (register, post, search, start Deal, confirm receipt) are run, then each completes. |

---

## 11. Traceability (Goals $\rightarrow$ FRs)

| Goal | Requirements |
| :--- | :--- |
| **G-1** | FR-04 |
| **G-2** | FR-04, FR-05, FR-06, FR-07 |
| **G-3** | FR-02, FR-03 |
| **G-4** | FR-08, FR-09, FR-10, FR-15, FR-16 |
| **G-5** | FR-11, FR-12, FR-13 |
| **Supports all** | FR-01, FR-14, NFR-01 to NFR-04 |

---

## 12. Open Questions

> **Resolved and removed:** OQ-03, OQ-05, OQ-09, OQ-10, OQ-11, OQ-13 (Deliverable 2); OQ-02, OQ-04, OQ-08, OQ-14, OQ-16 (this version, see Section 13). OQ-01 is partly resolved.

| ID | Question | Status |
| :--- | :--- | :--- |
| **OQ-01** | Which FAST email domain(s) are accepted? (Verification by emailed link is decided.) | Unresolved |
| **OQ-06** | What does a Report change (does the Listing stay visible until an Admin acts)? Is there a limit per User? | Unresolved |
| **OQ-07** | How many days before expiry is the Reminder sent? Is there a limit on Renew and Relist? | Unresolved |
| **OQ-12** | Can Users message after a Listing is Sold or Expired? | Unresolved |
| **OQ-15** | How long does a suspension last, and how is a User reinstated? | Unresolved |
| **OQ-17** | If an Admin never decides an open Dispute, should the Buyer or Seller be reminded, or should it escalate? (BR-26 says no time limit for now.) | New, unresolved |

---

## 13. Change Record – TA Feedback of 7 Nov 2026

**Source:** Email from Ms. Maryam Farooq (TA), asking us to (1) complete the simulated purchase flow and (2) finalize refund/expiry behaviour and Dispute handling at the 7-day boundary, to confirm with the client, and to update requirements, rules, flows and acceptance criteria consistently.

| ID | Question (OQ) | Decision | Alternatives we looked at | Why | Client confirmation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **D23** | How is the Hold funded? (OQ-02) | Simulated balance per User, PKR 100,000 at verification, test-fund top-up, Hold moves available $\rightarrow$ held. | (a) Button only with no balance; (b) balance with no top-up. | (a) cannot show an unaffordable purchase and gives Release/Refund nothing to move. (b) strands Buyers of items above 100,000 (laptops). | Confirmed 10/11/2026 – approved, no modifications |
| **D24** | Can the Seller decline a Hold? (OQ-14) | Yes, with a reason, while no Dispute is open. Decline = Refund, Listing back to Active, no Admin needed. | (a) No decline, Seller must raise a Dispute; (b) Seller must first accept every Deal. | (a) loads every cancelled sale onto the Admin. (b) adds an extra Deal state and a Seller deadline that nobody asked for. | Confirmed 10/11/2026 – approved, no modifications |
| **D25** | Deal and Listing states after each outcome | Deal: Hold $\rightarrow$ Released or Refunded (no other states). Listing: Active $\rightarrow$ In Hold $\rightarrow$ Sold (Release) or Active (Refund/Decline); stays hidden if the Seller is suspended or banned. | Add “Pending” and “Declined” Deal states. | Three states match the existing glossary; the reason for a Refund is stored as data. | Confirmed 10/11/2026 – approved, no modifications |
| **D26** | After Refund, resume or restart expiry? (OQ-08) | Resume the Remaining period, but never less than 3 days. | (a) Restart 14 days; (b) pure resume with no minimum. | (a) lets a Listing stay alive forever through repeated Holds and Refunds. (b) can expire the Listing minutes after a Refund through no fault of the Seller. | Confirmed 10/11/2026 – approved, no modifications |
| **D27** | Dispute at the 7-day boundary (OQ-04) | Accepted only before the Auto-release time; at or after it, refused and Deal is Released. No Dispute after Release. | (a) Allow Dispute for some days after Release; (b) let the scheduled job decide. | (a) would require clawback from a Seller’s balance. (b) makes the result depend on when the job runs. | Confirmed 10/11/2026 – approved, no modifications |
| **D28** | Warn the Buyer before Auto-release? (OQ-16) | Yes, email 1 day before. | No warning. | Buyer has a fair chance to act before the boundary. | Confirmed 10/11/2026 – approved, no modifications |
| **D29** | Dispute time limit and open Dispute (OQ-04, OQ-17) | No separate limit; Dispute is raised before the Auto-release time and stays open until an Admin decides. | Auto-escalate after N days. | Out of scope for a three-member team; kept as OQ-17. | Confirmed 10/11/2026 – approved, no modifications |
| **D30** | Banned Seller’s Listing after a Refund | Stays hidden (BR-19). | Return to Active. | Banned User’s Listings must not be searchable. | Confirmed 10/11/2026 – approved, no modifications |

> **Client confirmation:** The decisions above were proposed by the team and confirmed with the client (Shehryar Atif) and the TA on 10 Nov 2026. Answer: approved with no modifications. If the client later answers differently, change only the affected FR/BR/AC and the matching ADR.

### Listing and Deal states (summary)

| Event | Deal state | Listing status | Simulated balance |
| :--- | :--- | :--- | :--- |
| **Buyer starts Deal (enough balance)** | Hold | Active $\rightarrow$ In Hold | Buyer: available $-$ price, held $+$ price |
| **Buyer starts Deal (not enough balance)** | none | unchanged | unchanged |
| **Buyer confirms receipt** | Hold $\rightarrow$ Released | In Hold $\rightarrow$ Sold | Buyer held $-$ price; Seller available $+$ price |
| **Auto-release ($7 \times 24$ h, no Dispute before)** | Hold $\rightarrow$ Released | In Hold $\rightarrow$ Sold | same as above |
| **Seller Declines** | Hold $\rightarrow$ Refunded | In Hold $\rightarrow$ Active (expiry per BR-23) | Buyer held $-$ price; Buyer available $+$ price |
| **Dispute raised before Auto-release time** | Hold (Dispute open) | In Hold | unchanged |
| **Admin decides Release** | Hold $\rightarrow$ Released | In Hold $\rightarrow$ Sold | as Release |
| **Admin decides Refund** | Hold $\rightarrow$ Refunded | In Hold $\rightarrow$ Active (expiry per BR-23), or hidden if Seller banned | as Refund |

### Demonstration cases

| Change | Normal case | Failure / boundary case |
| :--- | :--- | :--- |
| **CR-1 purchase flow** | Buyer with 100,000 buys a 4,500 Listing: Buyer 95,500 available + 4,500 held, Listing In Hold (AC-09e). Seller Declines with a reason: Buyer back to 100,000, Listing Active (AC-16a). | Buyer with 4,000 tries a 4,500 Listing: refused, nothing changes, then top-up of 1,000 works (AC-09f). Seller tries to Decline with a Dispute open: refused (AC-16b). |
| **CR-2 refund and Dispute boundary** | Hold starts with 9 days left; Refund 3 days later: new expiry is 9 days after the Refund (AC-05c). Dispute at day 6 + 23 h stops Auto-release; Admin Refunds (AC-11e). | Hold starts with 1 day left: expiry after Refund is 3 days (AC-05d). Dispute 1 second before the deadline is accepted (AC-11c); at exactly the deadline, or 2 minutes late with the job not run yet, it is refused and the Deal is Released (AC-11d). |

*All eight cases are run as automated checks (30 assertions in total) in `demo/deal_lifecycle_demo.py` (output in `demo/demo_output.txt`).*