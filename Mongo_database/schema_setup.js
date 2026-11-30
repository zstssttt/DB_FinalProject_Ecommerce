// schema_setup.js  —  STRUCTURE ONLY for the `ecommerce` products catalog (Part 3)
// This script builds the container and the rules; the DATA lives in products.json.
//
// Workflow (run in this order):
//   1) mongosh < schema_setup.js                       # create empty validated collection + indexes
//   2) mongoimport --db ecommerce --collection products \
//        --file products.json --jsonArray              # load the data (keeps validator + indexes)
//
// NOTE: step 1 drops and recreates the collection, so run it BEFORE importing data.
// IDs follow the team convention: product_id P#####, variant_id V######.

const eco = db.getSiblingDB('ecommerce');

// ---------------------------------------------------------------------------
// 1. (Re)create the products collection with a $jsonSchema validator
// ---------------------------------------------------------------------------
eco.products.drop();
eco.createCollection('products', {
  validator: {
    $jsonSchema: {
      bsonType: 'object',
      required: ['_id', 'product_id', 'name', 'category', 'base_price', 'created_at', 'variants'],
      properties: {
        _id:        { bsonType: 'string' },                          // equals product_id
        product_id: { bsonType: 'string', pattern: '^P[0-9]{5}$' },
        name:       { bsonType: 'string' },
        category:   { enum: ['fashion', 'headphones', 'home_decor'] },
        brand:      { bsonType: 'string' },
        base_price: { bsonType: ['double', 'int'], minimum: 0 },
        created_at: { bsonType: 'date' },
        attributes: { bsonType: 'object' },                          // category-specific, free-form
        variants: {
          bsonType: 'array',
          minItems: 1,
          items: {
            bsonType: 'object',
            required: ['variant_id', 'sku_attrs', 'stock', 'price'],
            properties: {
              variant_id: { bsonType: 'string', pattern: '^V[0-9]{6}$' },
              sku_attrs:  { bsonType: 'object' },
              stock:      { bsonType: ['int', 'long', 'double'], minimum: 0 },
              price:      { bsonType: ['double', 'int'], minimum: 0 }
            }
          }
        }
      }
    }
  },
  validationLevel: 'moderate',
  validationAction: 'error'
});

// ---------------------------------------------------------------------------
// 2. Indexes (keep Part 2 Tasks 1/3/4 under the 2s budget)
// ---------------------------------------------------------------------------
eco.products.createIndex({ category: 1 });                                 // Task 1, 4
eco.products.createIndex({ 'variants.stock': 1 });                         // Task 3 (multikey)
eco.products.createIndex({ category: 1, 'variants.sku_attrs.color': 1 });  // Task 4
eco.products.createIndex({ category: 1, 'variants.sku_attrs.size': 1 });   // Task 4

print('products collection created (empty) with validator + ' +
      eco.products.getIndexes().length + ' indexes.');
print('Next: mongoimport --db ecommerce --collection products --file products.json --jsonArray');
