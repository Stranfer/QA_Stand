# Проверочные SQL-запросы для тестирования БД (`users.db`)

В данном документе собраны диагностические и проверочные SQL-запросы.


### SQL-01: Просмотр всех зарегистрированных пользователей
* **Цель проверки:** Убедиться, что данные пользователя корректно записываются в таблицу `users` после регистрации через UI или API.
```sql
SELECT * FROM users;
```

### SQL-02: Связь пользователей и их оформленных заказов (`INNER JOIN`)
* **Цель проверки:** Проверить целостность связи между таблицами `users` и `orders`, выведя ID покупателя и сумму каждого его заказа.
```sql
SELECT users.id, orders.total_price 
FROM users
JOIN orders ON users.id = orders.user_id;
```

### SQL-03: Фильтрация валидных заказов с сортировкой по убыванию суммы
* **Цель проверки:** Получить список пользователей (ID и логин) и суммы их заказов с исключением записей (`total_price <= 0`), отсортированных от самой крупной суммы к меньшей.
```sql
SELECT users.id, users.login, orders.total_price 
FROM users
JOIN orders ON users.id = orders.user_id
WHERE orders.total_price > 0
ORDER BY orders.total_price DESC;
```


### SQL-04: Подсчет общей суммы всех заказов по каждому покупателю
* **Цель проверки:** Проверить корректность суммирования стоимости нескольких заказов одного пользователя (`SUM` + `GROUP BY`).
```sql
SELECT users.id, users.login, SUM(orders.total_price) AS total_spent
FROM users
JOIN orders ON users.id = orders.user_id
GROUP BY users.id;
```

### SQL-05: Полная сводка по всем пользователям, включая тех, у кого нет заказов (`LEFT JOIN`)
* **Цель проверки:** Убедиться, что пользователи без оформленных заказов не теряются при выборке.
```sql
SELECT 
    users.id, 
    users.login, 
    COUNT(orders.id) AS orders_count
FROM users
LEFT JOIN orders ON users.id = orders.user_id
GROUP BY users.id;
```


### SQL-06: Поиск заказов с отрицательной или нулевой итоговой суммой
* **Цель проверки:** Выявление записей в таблице `orders`, возникших из-за отсутствия валидации отрицательного количества товара при оформлении заказа (дефект BUG-11).
```sql
SELECT users.id, users.login, orders.id AS order_id, orders.total_price
FROM users
JOIN orders ON users.id = orders.user_id
WHERE orders.total_price <= 0;
```

### SQL-07: Поиск товаров с отрицательным остатком на складе
* **Цель проверки:** Контроль корректности списания остатков в таблице `products` при оформлении заказов (дефект BUG-12).
```sql
SELECT id, name, price, stock 
FROM products 
WHERE stock < 0;
```
