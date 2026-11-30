// behavior_events.js  —  Part 9 (behavior tracking) for the `ecommerce` MongoDB database
// Run it one of two ways:
//   (a) Terminal:         mongosh < behavior_events.js
//   (b) DataGrip console: paste the whole file into a MongoDB Query Console and run
//
// Creates the `events` collection (one polymorphic, append-only document per interaction)
// with a $jsonSchema validator + indexes, inserts a realistic slice of Sarah's (U00001)
// behavior, and demonstrates Part 2 Tasks 2, 5, 6.
// IDs follow the team convention: user U#####, product P#####, variant V######,
// session S######, cart C######. Timestamps are stored in UTC.

const eco = db.getSiblingDB('ecommerce');

// ---------------------------------------------------------------------------
// 1 + 2. (Re)create the events collection with schema validation
// ---------------------------------------------------------------------------
eco.events.drop();
eco.createCollection('events', {
  validator: {
    $jsonSchema: {
      bsonType: 'object',
      required: ['event_type', 'user_id', 'ts'],
      properties: {
        event_type:    { enum: ['view', 'search', 'click', 'cart_add', 'cart_remove'] },
        user_id:       { bsonType: 'string', pattern: '^U[0-9]{5}$' },
        session_id:    { bsonType: 'string' },
        device:        { enum: ['tablet', 'laptop', 'phone', 'desktop'] },
        ts:            { bsonType: 'date' },
        // type-specific fields (optional — each event carries only what it needs)
        product_id:    { bsonType: 'string' },
        category:      { bsonType: 'string' },
        dwell_ms:      { bsonType: ['int', 'long', 'double'], minimum: 0 },
        query:         { bsonType: 'string' },
        results_count: { bsonType: ['int', 'long', 'double'], minimum: 0 },
        position:      { bsonType: ['int', 'long', 'double'], minimum: 0 },
        variant_id:    { bsonType: 'string' },
        qty:           { bsonType: ['int', 'long', 'double'], minimum: 0 },
        cart_id:       { bsonType: 'string' }
      }
    }
  },
  validationLevel: 'moderate',
  validationAction: 'error'
});

// ---------------------------------------------------------------------------
// 3. Indexes
// ---------------------------------------------------------------------------
eco.events.createIndex({ user_id: 1, event_type: 1, ts: -1 }); // Task 2 + Task 6
eco.events.createIndex({ event_type: 1, product_id: 1 });      // Task 5
eco.events.createIndex({ ts: 1 });                             // general time-range

// ---------------------------------------------------------------------------
// 4. Sample data: a slice of Sarah's behavior (full 500k comes from the generator)
// ---------------------------------------------------------------------------
const day = 24 * 60 * 60 * 1000;
const ago = n => new Date(Date.now() - n * day);   // helper: n days ago (stays "recent")

eco.events.insertMany([
  // ---- VIEWS (power Task 2 "last 5 viewed" and Task 5 "views per product") ----
  { event_type: 'view', user_id: 'U00001', session_id: 'S000001', device: 'tablet', ts: ago(170), product_id: 'P00001', category: 'headphones', dwell_ms: 30000 },
  { event_type: 'view', user_id: 'U00001', session_id: 'S000020', device: 'laptop', ts: ago(30),  product_id: 'P00001', category: 'headphones', dwell_ms: 52000 },
  { event_type: 'view', user_id: 'U00001', session_id: 'S000041', device: 'tablet', ts: ago(3),   product_id: 'P00001', category: 'headphones', dwell_ms: 45000 },
  { event_type: 'view', user_id: 'U00001', session_id: 'S000022', device: 'laptop', ts: ago(20),  product_id: 'P01234', category: 'fashion',    dwell_ms: 38000 },
  { event_type: 'view', user_id: 'U00001', session_id: 'S000042', device: 'phone',  ts: ago(2),   product_id: 'P01234', category: 'fashion',    dwell_ms: 27000 },
  { event_type: 'view', user_id: 'U00001', session_id: 'S000043', device: 'tablet', ts: ago(1),   product_id: 'P02500', category: 'home_decor', dwell_ms: 61000 },

  // ---- SEARCHES (power Task 6 — chosen UTC times hit all 4 Chicago periods) ----
  // Chicago = UTC-6 in November.  08:30Z->02:30 night ; 09:00Z->03:00 night ;
  // 15:00Z->09:00 morning ; 20:00Z->14:00 afternoon ; 01:00Z->19:00(prev) evening.
  { event_type: 'search', user_id: 'U00001', session_id: 'S000030', device: 'tablet', ts: ISODate('2026-11-25T08:30:00Z'), query: 'noise cancelling headphones', results_count: 37 },
  { event_type: 'search', user_id: 'U00001', session_id: 'S000041', device: 'tablet', ts: ISODate('2026-11-27T09:00:00Z'), query: 'noise cancelling headphones', results_count: 37 },
  { event_type: 'search', user_id: 'U00001', session_id: 'S000031', device: 'laptop', ts: ISODate('2026-11-26T15:00:00Z'), query: 'wireless earbuds',            results_count: 54 },
  { event_type: 'search', user_id: 'U00001', session_id: 'S000032', device: 'laptop', ts: ISODate('2026-11-26T20:00:00Z'), query: 'summer dress',                results_count: 88 },
  { event_type: 'search', user_id: 'U00001', session_id: 'S000033', device: 'phone',  ts: ISODate('2026-11-27T01:00:00Z'), query: 'ceramic vase',                results_count: 19 },

  // ---- CLICKS + CART ACTIONS (completeness; feed the funnel / graph) ----
  { event_type: 'click',    user_id: 'U00001', session_id: 'S000041', device: 'tablet', ts: ago(3), product_id: 'P00001', position: 2 },
  { event_type: 'cart_add', user_id: 'U00001', session_id: 'S000041', device: 'tablet', ts: ago(3), product_id: 'P00001', variant_id: 'V000001', qty: 1, cart_id: 'C000001' }
]);

// ---------------------------------------------------------------------------
// 5. Demonstrate the Part 2 tasks
// ---------------------------------------------------------------------------
print('events count: ' + eco.events.countDocuments());

print('\n=== Task 2: last 5 products Sarah viewed in the past 6 months (newest first) ===');
const sixMonthsAgo = new Date(Date.now() - 182 * day);
printjson(eco.events.find(
  { user_id: 'U00001', event_type: 'view', ts: { $gte: sixMonthsAgo } },
  { _id: 0, product_id: 1, category: 1, ts: 1 }
).sort({ ts: -1 }).limit(5).toArray());

print('\n=== Task 5: views per product, most viewed first ===');
printjson(eco.events.aggregate([
  { $match: { event_type: 'view' } },
  { $group: { _id: '$product_id', views: { $sum: 1 } } },
  { $sort: { views: -1 } }
]).toArray());

print('\n=== Task 6: Sarah searches past 30 days, by term + Chicago time-of-day ===');
const thirtyDaysAgo = new Date(Date.now() - 30 * day);
printjson(eco.events.aggregate([
  { $match: { user_id: 'U00001', event_type: 'search', ts: { $gte: thirtyDaysAgo } } },
  { $addFields: { localHour: { $hour: { date: '$ts', timezone: 'America/Chicago' } } } },
  { $addFields: { period: { $switch: { branches: [
        { case: { $lt: ['$localHour', 6]  }, then: 'night' },
        { case: { $lt: ['$localHour', 12] }, then: 'morning' },
        { case: { $lt: ['$localHour', 18] }, then: 'afternoon' }
      ], default: 'evening' } } } },
  { $group: { _id: { term: '$query', period: '$period' }, count: { $sum: 1 } } },
  { $sort: { count: -1 } }
]).toArray());
