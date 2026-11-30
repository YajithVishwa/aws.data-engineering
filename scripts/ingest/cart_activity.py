import boto3
import random
from collections import Counter
from datetime import datetime, timedelta, timezone

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('retailflow-carts')
ConditionalCheckFailed = table.meta.client.exceptions.ConditionalCheckFailedException

product_ids = [f'PROD#{i:04d}' for i in range(1, 101)]

items = []
carts = {}


def stamp(update_date):
    updated_at = update_date.strftime('%Y-%m-%dT%H:%M:%SZ')
    ttl = int((update_date + timedelta(days=7)).timestamp())
    return updated_at, ttl


for ids in range(1, 51):
    pk = f'CUST#{ids:04d}'

    for cart_no in range(1, random.randint(1, 3) + 1):
        cart_id = f'CART#{cart_no:04d}'
        status = random.choice(['OPEN', 'PAID', 'DELIVERED', 'RETURNED']) if cart_no > 1 else 'OPEN'
        update_date = datetime.now(timezone.utc) - timedelta(hours=random.randint(0, 72))
        updated_at, ttl = stamp(update_date)

        meta = {
            'PK': pk,
            'SK': f'{cart_id}#META',
            'cart_id': cart_id,
            'status': status,
            'updated_at': updated_at
        }
        if status == 'OPEN':
            meta['GSI1PK'] = 'OPEN'
            meta['GSI1SK'] = f'{updated_at}#{pk}#{cart_id}'
            meta['ttl'] = ttl
        items.append(meta)

        lines = {}
        for product_id in random.sample(product_ids, random.randint(1, 5)):
            line = {
                'PK': pk,
                'SK': f'{cart_id}#ITEM#{product_id}',
                'cart_id': cart_id,
                'product_id': product_id,
                'quantity': random.randint(1, 5),
                'updated_at': updated_at
            }
            if status == 'OPEN':
                line['ttl'] = ttl
            items.append(line)
            lines[product_id] = line['quantity']

        carts[(pk, cart_id)] = {'status': status, 'lines': lines, 'next_cart': cart_no + 1}

with table.batch_writer() as batch:
    for item in items:
        batch.put_item(Item=item)

print(f'initial load: {len(items)} items, {len(carts)} carts')


def touch(pk, cart_id, update_date):
    updated_at, ttl = stamp(update_date)
    table.update_item(
        Key={'PK': pk, 'SK': f'{cart_id}#META'},
        UpdateExpression='SET updated_at = :u, GSI1SK = :g, #ttl = :t',
        ConditionExpression='#status = :open',
        ExpressionAttributeNames={'#status': 'status', '#ttl': 'ttl'},
        ExpressionAttributeValues={
            ':u': updated_at,
            ':g': f'{updated_at}#{pk}#{cart_id}',
            ':t': ttl,
            ':open': 'OPEN'
        }
    )
    for product_id in carts[(pk, cart_id)]['lines']:
        table.update_item(
            Key={'PK': pk, 'SK': f'{cart_id}#ITEM#{product_id}'},
            UpdateExpression='SET updated_at = :u, #ttl = :t',
            ExpressionAttributeNames={'#ttl': 'ttl'},
            ExpressionAttributeValues={':u': updated_at, ':t': ttl}
        )
    return updated_at, ttl


def add_item(pk, cart_id):
    cart = carts[(pk, cart_id)]
    product_id = random.choice([p for p in product_ids if p not in cart['lines']])
    updated_at, ttl = touch(pk, cart_id, datetime.now(timezone.utc))
    quantity = random.randint(1, 5)
    table.put_item(Item={
        'PK': pk,
        'SK': f'{cart_id}#ITEM#{product_id}',
        'cart_id': cart_id,
        'product_id': product_id,
        'quantity': quantity,
        'updated_at': updated_at,
        'ttl': ttl
    })
    cart['lines'][product_id] = quantity


def change_quantity(pk, cart_id):
    cart = carts[(pk, cart_id)]
    if not cart['lines']:
        return add_item(pk, cart_id)
    product_id = random.choice(list(cart['lines']))
    quantity = random.randint(1, 10)
    touch(pk, cart_id, datetime.now(timezone.utc))
    table.update_item(
        Key={'PK': pk, 'SK': f'{cart_id}#ITEM#{product_id}'},
        UpdateExpression='SET quantity = :q',
        ConditionExpression='attribute_exists(PK)',
        ExpressionAttributeValues={':q': quantity}
    )
    cart['lines'][product_id] = quantity


def remove_item(pk, cart_id):
    cart = carts[(pk, cart_id)]
    if not cart['lines']:
        return add_item(pk, cart_id)
    product_id = random.choice(list(cart['lines']))
    touch(pk, cart_id, datetime.now(timezone.utc))
    table.delete_item(Key={'PK': pk, 'SK': f'{cart_id}#ITEM#{product_id}'})
    del cart['lines'][product_id]


def checkout(pk, cart_id):
    cart = carts[(pk, cart_id)]
    updated_at, _ = stamp(datetime.now(timezone.utc))
    table.update_item(
        Key={'PK': pk, 'SK': f'{cart_id}#META'},
        UpdateExpression='SET #status = :paid, updated_at = :u REMOVE GSI1PK, GSI1SK, #ttl',
        ConditionExpression='#status = :open',
        ExpressionAttributeNames={'#status': 'status', '#ttl': 'ttl'},
        ExpressionAttributeValues={':paid': 'PAID', ':open': 'OPEN', ':u': updated_at}
    )
    for product_id in cart['lines']:
        table.update_item(
            Key={'PK': pk, 'SK': f'{cart_id}#ITEM#{product_id}'},
            UpdateExpression='SET updated_at = :u REMOVE #ttl',
            ExpressionAttributeNames={'#ttl': 'ttl'},
            ExpressionAttributeValues={':u': updated_at}
        )
    cart['status'] = 'PAID'


def abandon(pk, cart_id):
    touch(pk, cart_id, datetime.now(timezone.utc) - timedelta(hours=random.randint(25, 96)))


def new_cart(pk, _):
    next_cart = max(c['next_cart'] for (p, _), c in carts.items() if p == pk)
    cart_id = f'CART#{next_cart:04d}'
    updated_at, ttl = stamp(datetime.now(timezone.utc))
    table.put_item(
        Item={
            'PK': pk,
            'SK': f'{cart_id}#META',
            'cart_id': cart_id,
            'status': 'OPEN',
            'updated_at': updated_at,
            'GSI1PK': 'OPEN',
            'GSI1SK': f'{updated_at}#{pk}#{cart_id}',
            'ttl': ttl
        },
        ConditionExpression='attribute_not_exists(PK)'
    )
    for (p, _), c in carts.items():
        if p == pk:
            c['next_cart'] = next_cart + 1
    carts[(pk, cart_id)] = {'status': 'OPEN', 'lines': {}, 'next_cart': next_cart + 1}
    add_item(pk, cart_id)


operations = {
    'add_item': (add_item, 30),
    'change_quantity': (change_quantity, 25),
    'remove_item': (remove_item, 15),
    'checkout': (checkout, 10),
    'abandon': (abandon, 10),
    'new_cart': (new_cart, 10)
}

performed = Counter()
failed = Counter()

for _ in range(300):
    name = random.choices(list(operations), weights=[w for _, w in operations.values()])[0]
    open_carts = [k for k, c in carts.items() if c['status'] == 'OPEN']
    pk, cart_id = random.choice(open_carts if open_carts and random.random() < 0.85 else list(carts))
    try:
        operations[name][0](pk, cart_id)
        performed[name] += 1
    except ConditionalCheckFailed:
        failed[name] += 1

print(f'performed: {sum(performed.values())} {dict(performed)}')
print(f'ConditionalCheckFailedException: {sum(failed.values())} {dict(failed)}')
