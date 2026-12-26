# PulseFeedback — Customer Feedback System

ADBMS mini project using Flask, HTML, CSS, JavaScript and SQL Server.

## New customer flow

1. Open the home page and sign in, or create an account.
2. Browse the product catalogue.
3. Open a product to view its category, description, photo and current rating.
4. Choose a 1–5 star rating, write an optional comment and submit feedback.

## Important database setup

This project adds two columns to the existing database:

- `CUSTOMER.password_hash` — stores a secure password hash for customer login.
- `PRODUCT.image_url` — stores each product's photo URL.

In SQL Server Management Studio, open and execute:

`sql/customer_feedback_upgrade.sql`

This is an additive migration. It does not drop tables or remove existing feedback. Existing customer records can activate their account by using **Create account** with the same email address and setting a password.

Do **not** rerun the original database reset/seed SQL script on a database that already contains your project data.

## Python setup

Keep your existing `.env` file. It already contains your local SQL Server connection settings. Do not share it or replace it with `.env.example`.

Install dependencies:

```bat
python -m pip install -r requirements.txt
```

Start the app:

```bat
python app.py
```

Open:

`http://127.0.0.1:5000`

## Project structure

```text
Customer_Feedback_System/
├── app.py
├── db.py
├── .env
├── requirements.txt
├── README.md
├── sql/
│   └── customer_feedback_upgrade.sql
├── templates/
│   ├── login.html
│   ├── products.html
│   └── product_detail.html
└── static/
    ├── style.css
    ├── auth.js
    ├── products.js
    ├── product.js
    └── images/
        └── product-placeholder.svg
```

## Existing pages and admin features

The customer-facing pages are connected to the same Flask app and database. The original backend features are available from the new `/admin` console:

- Overview dashboard and summary cards
- All customer feedback
- Good reviews, reported issues and suggestions
- Rating and product analytics
- Customer and administrator lists
- Report history and report creation

The current upload included the Flask backend and project structure, but not the original `templates/index.html`, `static/style.css`, or `static/script.js` source files. Therefore the admin interface here is a new matching page wired to the backend APIs, rather than a pixel-for-pixel merge of those missing frontend files.

The supplied `ADMIN` table contains `admin_id`, `name` and `role`, but no admin email/password. The `/admin` page is therefore for a local academic demo and is not protected by a separate administrator login. Do not publish it to the internet without adding proper admin authentication.

## Existing database features retained

The original Flask API routes for dashboard statistics, products, customers, feedback records, reviews, analytics, admins and reports are kept in `app.py`.

The supplied SQL script includes `TR_AUTO_GOOD_REVIEW` and `TR_AUTO_BAD_REVIEW` triggers. The new feedback route inserts into `FEEDBACK` only; SQL Server creates the related good/bad review records through those triggers, avoiding duplicate review rows.

## Product photos

The migration fills `PRODUCT.image_url` for the six sample products in the supplied SQL script. The product list reads the URLs from SQL Server. To change a photo, update the relevant row's `image_url` column in SSMS. If a URL is blank or unavailable, the page displays a local placeholder image.

The starter photos are linked from Unsplash and Ergoprise. Check the source site's current image terms before publishing the project publicly.
