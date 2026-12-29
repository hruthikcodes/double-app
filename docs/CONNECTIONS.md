# Connected services

NextBanyan works without any of these. Each one switches on when its settings are filled in on the
server; until then it's off and people don't see it. **Admin → Settings → Connections** shows which
ones work.

## Entering settings

The settings hold passwords and keys. Type them only into this file on the server: never into a
chat, an email or Git.

```bash
sudoedit /opt/double/backend/.env      # add the lines for the service, then save
sudo systemctl restart double-api      # takes a few seconds
```

To switch a service off again, delete its lines and restart.

## Email

Sends people their updates (offers, approvals, payments) and password-reset links. People confirm
their address first; every email has an unsubscribe link.

1. **Choose a mail service with SMTP.** Oracle's Email Delivery fits this server: 3,000 emails a
   month are free. Zoho Mail, Google Workspace and others work the same way.
2. **Set up the sender**, for example `updates@nextbanyan.in`. With Oracle, in the console under
   Email Delivery: add the domain `nextbanyan.in`, add `updates@nextbanyan.in` as an approved
   sender, and create SMTP credentials for your user (the password is shown once).
3. **Add the DNS records it shows** (SPF and DKIM) where you bought the domain. Without them, emails
   land in spam.
4. **Enter the settings:**

   ```
   SMTP_HOST=the SMTP endpoint your mail service shows
   SMTP_PORT=587
   SMTP_USERNAME=…
   SMTP_PASSWORD=…
   SMTP_FROM=NextBanyan <updates@nextbanyan.in>
   ```

5. **Test it:** restart, then Admin → Settings → Connections → "Send me a test".

## WhatsApp

Messages people about offers, approvals and payments. They connect their number themselves, by
sending one message with a code from their account page, and stop with "STOP". Meta charges for
messages, so only what needs an answer or is about money is sent, at most one every 30 minutes.

1. **Create the accounts:** a Meta business portfolio (verified with your business documents) and an
   app of type Business at <https://developers.facebook.com> with the WhatsApp product. Add a phone
   number that isn't used in the WhatsApp app on a phone.
2. **Create the message template** in WhatsApp Manager. It must be approved with exactly these parts:

   | Part | Value |
   |---|---|
   | Name | `account_update` |
   | Category, language | Utility, English (`en`) |
   | Body | `Hi {{1}}, there's news on your NextBanyan account: {{2}}. Open NextBanyan to see the details. Reply STOP to turn these messages off.` |
   | Button | Visit website, "Open NextBanyan", dynamic URL `https://nextbanyan.in/{{1}}` |

3. **Create a permanent token:** a system user in the business settings with access to the app and
   the permission `whatsapp_business_messaging`.
4. **Enter the settings:**

   ```
   WHATSAPP_NUMBER=+91…              (the number people write to)
   WHATSAPP_PHONE_NUMBER_ID=…        (from the app's WhatsApp page; not the number itself)
   WHATSAPP_TOKEN=…
   WHATSAPP_APP_SECRET=…             (the app's Settings → Basic)
   WHATSAPP_VERIFY_TOKEN=…           (make up a long random text)
   ```

5. **Connect the replies:** restart, then in the app's WhatsApp → Configuration enter the callback
   URL `https://nextbanyan.in/api/v1/webhooks/whatsapp` and the same verify token, and subscribe to
   `messages`.
6. **Test it:** your account page → "Connect WhatsApp", and send the message it prepares.

## Razorpay (online payments)

Brands pay invoices, or pay in advance for a Launch Campaign, by UPI, card or net banking. They pay
on Razorpay's own page, so card details never reach NextBanyan. Paid invoices are marked paid by
themselves. Razorpay keeps a fee from each payment and sends the rest to your bank account.

1. **Create an account** at <https://razorpay.com> with your business details and bank account.
   Before approving live payments, Razorpay checks that the website has contact, terms, privacy and
   refund pages.
2. **Start with test keys:** switch the dashboard to Test Mode, then create an API key under
   Account & Settings → API Keys (the secret is shown once).
3. **Add a webhook** in the same mode, under Webhooks:
   - URL `https://nextbanyan.in/api/v1/webhooks/razorpay`
   - Secret: make up a long random text
   - Events: `payment_link.paid`, `payment_link.cancelled`, `payment_link.expired`
4. **Enter the settings:**

   ```
   RAZORPAY_KEY_ID=rzp_test_…
   RAZORPAY_KEY_SECRET=…
   RAZORPAY_WEBHOOK_SECRET=…      (the text from step 3)
   ```

5. **Test it:** restart, then Admin → Settings → Connections → "Make a test payment". With test keys
   no real money moves and brands don't see the payment buttons.
6. **Go live:** once Razorpay approves the account, create a key and the same webhook in Live Mode,
   replace the three settings and restart. Brands now see "Pay online".

Refunds stay in your hands: refund in the Razorpay dashboard, then record the refund on the campaign.
If someone pays an invoice that was already paid another way, you get a "Refund needed" notice.

## Instagram

Creators log in on instagram.com to prove a page is theirs, without a code in the bio. From then on
the page's follower count, and the views, reach, shares and likes of its Launch Campaign posts, come
from Instagram once a day instead of from screenshots. NextBanyan can only read: it can't post or see
messages. It works with Instagram's Business and Creator accounts; stories still need a screenshot.

1. **Create an app** at <https://developers.facebook.com>, use case "Other", type "Business" (the app
   you made for WhatsApp works too), and add the product **Instagram**.
2. **Open** Instagram → API setup with Instagram login → 3. Set up Instagram business login →
   Business login settings, and enter:

   | Field | Value |
   |---|---|
   | OAuth redirect URIs | `https://nextbanyan.in/app/instagram` |
   | Deauthorize callback URL | `https://nextbanyan.in/api/v1/webhooks/instagram/removed` |
   | Data deletion request URL | `https://nextbanyan.in/api/v1/webhooks/instagram/delete-data` |

3. **Enter the settings:**

   ```
   INSTAGRAM_APP_ID=…          (Business login settings; not the ID at the top of the dashboard)
   INSTAGRAM_APP_SECRET=…      (same place)
   META_APP_SECRET=…           (App settings → Basic)
   ```

4. **Test it with your own page first:** add its Instagram account to the app under Instagram → API
   setup with Instagram login (the account must be public), restart, then log in to NextBanyan as
   that page → Profile → "Connect Instagram".
5. **Ask Meta to approve it.** Until then only accounts you added in step 4 can connect; everyone else
   sees an error from Instagram, so do this before telling creators about it. Request **Advanced
   Access** for `instagram_business_basic` and `instagram_business_manage_insights` under App Review.
   Meta wants:
   - a verified business (Business Verification, with your business documents);
   - an app icon, a business email and the address of your privacy policy page;
   - for each permission, a sentence on why you need it and a screen recording that shows it: connect
     a page, then its follower count on the profile (basic) and a post's results in a campaign
     (insights).

If someone removes NextBanyan in their Instagram settings, we lose access at once. If they ask
Instagram to have their data deleted, the results read from their posts are erased too.
