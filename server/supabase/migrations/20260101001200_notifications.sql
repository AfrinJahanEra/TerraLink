-- Phase 4: the server sends the emails, so each row of the history also says what kind of message it was and which
-- address it went to. That is what "send again to the people it failed for" and "don't remind twice a day" read.
alter table notification_logs
  add column kind text,
  add column recipient_email text;

create index notification_logs_recipient_idx on notification_logs (meeting_id, recipient_email, at desc);
