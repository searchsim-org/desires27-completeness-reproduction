"""Lossless transport projection; never rewrite questions, quotes, or source text."""
import json
from facilitator_contract import validate_message
def recover(text,contributions):
 t=text.strip()
 if t.startswith(chr(96)*3):t=t.split('\n',1)[1].rsplit(chr(96)*3,1)[0].strip()
 value=json.loads(t);rows=value if isinstance(value,list) else value['requests']
 if not isinstance(rows,list):raise ValueError('Request array required')
 result=[];provenance=[]
 for i,row in enumerate(rows):
  allowed={'clarification_question','neutral_clarification_question','neutral_question','contribution_id','request_id','source_quote'}
  if not isinstance(row,dict) or set(row)-allowed:raise ValueError('Unknown request fields')
  qkeys=[k for k in ['clarification_question','neutral_clarification_question','neutral_question'] if k in row]
  if len(qkeys)!=1:raise ValueError('Ambiguous question field')
  quote=row['source_quote'];matches=[cid for cid,source in contributions.items() if isinstance(quote,str) and quote and quote in source]
  if 'contribution_id' in row:
   cid=row['contribution_id']
   if cid not in matches:raise ValueError('Wrong explicit contributor')
   binding='original_contribution_id'
  elif len(matches)==1:cid=matches[0];binding='unique_exact_quote_source'
  else:raise ValueError('Ambiguous or absent exact source')
  result.append({'contribution_id':cid,'source_quote':quote,'clarification_question':row[qkeys[0]]})
  provenance.append({'row_index':i,'original_question_key':qkeys[0],'source_binding':binding,'request_id_used_as_contributor':False})
 message={'requests':result};validate_message(message,contributions)
 return message,provenance
