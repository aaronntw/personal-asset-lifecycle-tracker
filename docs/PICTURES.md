# Private S3-compatible pictures

Pictures are optional. Assets and Components work without object storage. Open a record's detail drawer to add/view/remove pictures. The first picture supplies the list/grid thumbnail. Each record supports up to 12 still JPEG, PNG or WebP files, each up to 8 MiB and 24 megapixels. The server corrects EXIF orientation, limits the stored image to 2400×2400, strips metadata, and stores a processed WebP plus a small thumbnail. Original upload files are not retained. Duplicate components copy notes but start with their own empty gallery; replacement keeps pictures with the original physical component.

## Configure an existing private bucket

Create a private bucket and a dedicated access key in MinIO or another S3-compatible provider. The app does not create buckets. It needs PutObject, GetObject and DeleteObject permission on its configured prefix. It does not need a public bucket or browser CORS configuration: uploads and authenticated image requests go through the tracker backend. Credentials stay on the server and are omitted from app state, client code and portable backups. [Boto3 supports custom endpoints](https://docs.aws.amazon.com/boto3/latest/guide/s3-examples.html), which this implementation uses for MinIO.

Add these variables to the **running tracker service's environment** in your TrueNAS custom app YAML (merge into its existing environment section):

```yaml
environment:
  S3_ENDPOINT_URL: "http://YOUR_MINIO_HOST:9000"
  S3_BUCKET: "asset-tracker-pictures"
  S3_REGION: "us-east-1"
  S3_ADDRESSING_STYLE: "path"
  S3_PREFIX: "personal-asset-lifecycle-tracker"
  S3_ACCESS_KEY_ID: "$S3_ACCESS_KEY_ID"
  S3_SECRET_ACCESS_KEY: "$S3_SECRET_ACCESS_KEY"
```

Provide the two key variables through your deployment's environment/secret mechanism. Do not post them in chat or commit them to Git. Use MinIO's **S3 API endpoint** (commonly port 9000), not its browser console (commonly 9001). The endpoint must be reachable from inside the tracker container. `localhost` points to that container, so it generally cannot identify a separate MinIO service. Use HTTPS when your storage endpoint is exposed beyond a trusted local network. TLS verification remains enabled.

For AWS S3, omit S3_ENDPOINT_URL and set your bucket's region. S3_ADDRESSING_STYLE supports `path` (default, suitable for MinIO), `virtual` and `auto`. Temporary credentials may also set S3_SESSION_TOKEN. `S3_ACCESS_KEY_ID_FILE`, `S3_SECRET_ACCESS_KEY_FILE` and `S3_SESSION_TOKEN_FILE` can point to mounted secret files instead of inline values. S3_PREFIX is an object-key prefix, not a host filesystem path. Keep its value under 350 characters.

The repository's Compose example passes the S3 variables from `.env`; a host `.env` alone does not inject them into arbitrary TrueNAS YAML. Redeploy after configuration changes. Integrations → Picture storage shows whether required settings are present; that indicator is configuration status, not a successful live connection test. Add a small picture to verify your actual endpoint, bucket and permissions.

An example restricted object policy for the bucket/prefix above:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
    "Resource": "arn:aws:s3:::asset-tracker-pictures/personal-asset-lifecycle-tracker/pictures/*"
  }]
}
```

Apply the equivalent policy through your provider. Keep the bucket private. Consult your provider's encryption, versioning and retention settings separately; deleting an object may retain earlier versions under those settings.

## Removal and recovery

Removing a picture hides it immediately and attempts to delete its processed image and thumbnail from storage. If storage deletion fails, a database cleanup record remains and the five-minute background job retries. Integrations shows the pending count and a Retry cleanup action. If the scheduler is disabled, use that action after restoring the connection. Asset/component deletion queues its pictures for cleanup in the same database transaction, so a failed owner deletion leaves active picture references intact.

Portable JSON backups include picture references and pending cleanup metadata, **not image bytes**. Back up the database and the corresponding bucket objects together. Restore the bucket objects at the same keys and configure credentials with access to the referenced buckets. Older backups without picture tables remain supported. Existing references retain their original bucket names; changing S3_BUCKET affects new uploads. All references use the currently configured endpoint, so migrate objects before changing endpoints. Duplicating a database against the same live bucket also shares its objects: deleting pictures in either restored instance can affect the other. Use separate copied buckets/objects for restore testing.

Uploads cannot be fully transactional across a database and an external object store. The app attempts cleanup on upload/database failures, but a crash or prolonged outage between writes can leave an unreferenced object. Keep bucket backups/lifecycle policies appropriate for your deployment.

Local tests use isolated S3 substitutes and SDK configuration checks. Browser upload/view checks used synthetic pictures and an in-memory store. No real MinIO/AWS credentials were supplied, so no successful live-provider integration is claimed.
