"""Preserve original writer behavior while adding globally scoped event IDs."""
import os
import re
from original_reliable_jsonl import JsonlWriter as OriginalJsonlWriter, write_all


def namespace_from_environment(environment):
    names = ['SOA_RUN_ID','SOA_FAMILY','SOA_SHARD_ID','SOA_ATTEMPT_ID']
    parts = []
    for name in names:
        value = environment.get(name,'')
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]*',value):
            raise ValueError('Missing or invalid event namespace: '+name)
        parts.append(value)
    return '/'.join(parts)


class JsonlWriter(OriginalJsonlWriter):
    def __enter__(self):
        self.namespace = namespace_from_environment(os.environ)
        return super().__enter__()

    def write_event(self,event):
        if not isinstance(event.get('event_id'),int) or event['event_id']<0:
            raise ValueError('Legacy event ID must be a nonnegative integer')
        if 'event_uid' in event or 'event_namespace' in event:
            raise ValueError('Generator supplied a colliding global event identity')
        event['event_namespace'] = self.namespace
        event['event_uid'] = self.namespace + ':' + str(event['event_id'])
        return super().write_event(event)
