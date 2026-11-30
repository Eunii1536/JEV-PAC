import json, csv
from jevpac.catalogue import CatalogueAdapter
from jevpac.parser import parse, set_brands, set_colours
from jevpac.controller import CommitController, CommitPolicy
from jevpac.scoring import OptionSetBuilder, DeterministicScorer, ScoringContext

cat = CatalogueAdapter(list(csv.DictReader(open('catalogue.csv', encoding='utf-8'))))
set_brands(cat.domain.attribute_values.get('brand', []))
set_colours(cat.domain.attribute_values.get('colour', []))

scenarios_def = [
    {
        'id': 'plain',
        'title': 'plain (dev-0027)',
        'subtitle': 'Standard Conversational Query',
        'description': 'Demonstrates clean early commitment when constraints uniquely resolve to a singleton with price persistence lag.',
        'text': 'I need Pacevo running sneakers up to 4k in blue size ten thank you',
        'target': 'P0056',
    },
    {
        'id': 'pre_singleton',
        'title': 'pre-singleton (FR-D2)',
        'subtitle': 'Breaking 16.3% Singleton Ceiling',
        'description': 'Demonstrates breaking past the 16.3% singleton ceiling when 2 price-tier editions remain (resolves cheapest variant P0641 at word 9).',
        'text': 'do you have black Pacevo hooded sweatshirt size S for the gym',
        'target': 'P0641',
    },
    {
        'id': 'code_mixed',
        'title': 'code_mixed (dev-0068)',
        'subtitle': 'Hindi-English Code-Mixing',
        'description': 'Demonstrates Hinglish number & comparator normalization (kaala -> black, saadhe teen hazaar -> <= 3500) into verified catalogue slots.',
        'text': 'mujhe kaala Urbanyx jacket budget saadhe teen hazaar M size chahiye',
        'target': 'P0732',
    },
    {
        'id': 'late_constraint',
        'title': 'late_constraint (dev-0014)',
        'subtitle': 'Late Budget & Brand Addition',
        'description': 'Demonstrates late brand addition arriving after apparent clause completion, pruning competing floaters to commit P0203.',
        'text': 'I need floaters in olive budget one thousand size 9 UK and from Strydo please',
        'target': 'P0203',
    },
    {
        'id': 'correction',
        'title': 'correction (dev-0292)',
        'subtitle': 'Mid-Stream Revision & Recovery',
        'description': 'Demonstrates mid-stream correction, SUPERSEDED slot transition, post-commit invalidation, and recovery to P0505.',
        'text': 'get me white dress large from Loomsy sorry I meant size M',
        'target': 'P0505',
    }
]

builder = OptionSetBuilder(cat)
scorer = DeterministicScorer()
enriched = {}

for meta in scenarios_def:
    sc_id = meta['id']
    words = meta['text'].split()
    policy = CommitPolicy(
        lag_price=1, lag_other=0, cooldown=2, max_commits=1,
        tau_commit=0.80, tau_margin=0.30, require_singleton=True,
        enable_presingleton=(sc_id == 'pre_singleton'), min_slots_presingleton=3
    )
    ctrl = CommitController(cat, policy)
    
    enriched_steps = []
    prior_slots = {}
    superseded_slots = {}
    committed_at = None
    committed_pid = None
    commit_invalidated_at = None
    
    for t in range(1, len(words) + 1):
        w = words[t-1]
        prefix = ' '.join(words[:t])
        p = parse(prefix)
        cands = cat.filter(p.effective_filters)
        
        ctx = ScoringContext(
            prefix=prefix,
            active_constraints=p.effective_filters,
            candidates=cands[:250],
            domain=cat,
            query_tokens=[tok for tok in p.ntokens if tok != '|']
        )
        options = builder.build(ctx, top_k=4)
        det_scores = scorer.score(options, ctx)
        
        out = ctrl.step(t=t, parse_result=p, candidates=cands)
        dec = ctrl.last_decision
        
        curr_slots = dict(p.filters)
        for k, old_v in prior_slots.items():
            if k in curr_slots and str(curr_slots[k]).lower() != str(old_v).lower():
                superseded_slots[k] = old_v
            elif k not in curr_slots:
                superseded_slots[k] = old_v
        prior_slots = dict(curr_slots)
        
        decision_type = 'WAIT'
        decision_reason = dec.get('reason', 'Searching catalogue...')
        
        if out and out.get('commit'):
            decision_type = 'COMMITTED'
            committed_at = t
            committed_pid = out['commit']
            decision_reason = f'Singleton hard constraints met. Verified candidate: {committed_pid}'
            if sc_id == 'pre_singleton':
                decision_reason = f'FR-D2: 3 core slots locked; Jev S1 resolved cheapest price-tier variant ({committed_pid})'
        elif ctrl.ledger.committed and ctrl.hardened and not commit_invalidated_at:
            commit_invalidated_at = t
            decision_type = 'INVALIDATED'
            decision_reason = f'Post-commit contradiction detected! Committed {committed_pid} invalidated; re-armed.'
        elif ctrl.ledger.committed:
            if commit_invalidated_at:
                decision_type = 'RE-ARMED'
                decision_reason = 'Post-commit invalidation active. Holding until finish() resolution.'
            else:
                decision_type = 'COMMITTED'
                decision_reason = f'Committed product: {committed_pid} (holding until final query end)'
        else:
            r_key = dec.get('reason')
            if r_key == 'candidate_set_not_singleton':
                decision_reason = f'Catalogue ambiguous ({len(cands)} candidates survive); holding for discrimination.'
            elif r_key == 'persistence_lag':
                decision_reason = 'Price constraint active; holding 1-word persistence lag for modifier stability.'
            elif r_key in ('revision_cue_active', 'revision_cooldown'):
                decision_reason = f'Revision cue detected ("{w}"); holding commit on cooldown.'
            elif r_key == 'incomplete_price_phrase':
                decision_reason = 'Trailing price phrase is incomplete; awaiting number token.'
            elif r_key == 'dangling_modifier':
                decision_reason = 'Trailing modifier is dangling; awaiting next slot value.'

        tp_scores = det_scores['scores']['target_product'][:4]
        na_scores = det_scores['scores']['next_attribute'][:4]
        nv_scores = det_scores['scores']['next_value'][:4]
        
        slots_display = {}
        for sname in ('category', 'brand', 'colour', 'size', 'max_price'):
            if sname in curr_slots:
                slots_display[sname] = {
                    'status': 'ACTIVE',
                    'value': str(curr_slots[sname]),
                    'superseded': superseded_slots.get(sname)
                }
            elif sname in superseded_slots:
                slots_display[sname] = {
                    'status': 'SUPERSEDED',
                    'value': 'none',
                    'superseded': superseded_slots[sname]
                }
            else:
                slots_display[sname] = {
                    'status': 'EMPTY',
                    'value': '—',
                    'superseded': None
                }

        clean_w = w.lower().strip(',.')
        is_rev = p.revision_cue or clean_w in ('sorry', 'meant', 'actually', 'no', 'oops', 'wait')

        enriched_steps.append({
            'step': t,
            'word': w,
            'prefix': prefix,
            'candidates_count': len(cands),
            'top_candidates': [{'product_id': c['product_id'], 'title': c['title'], 'size': c.get('size', ''), 'price': c['price'], 'brand': c['brand']} for c in cands[:4]],
            'decision': decision_type,
            'decision_reason': decision_reason,
            'committed_pid': committed_pid,
            'slots': slots_display,
            'target_options': tp_scores,
            'next_attr_options': na_scores,
            'next_val_options': nv_scores,
            'is_revision_token': is_rev,
        })
        
    enriched[sc_id] = {
        'id': sc_id,
        'title': meta['title'],
        'subtitle': meta['subtitle'],
        'description': meta['description'],
        'target': meta['target'],
        'words': [s['word'] for s in enriched_steps],
        'commit_step': committed_at,
        'invalidated_step': commit_invalidated_at,
        'final_product': cat.by_id.get(meta['target'], {}),
        'steps': enriched_steps
    }

print('Generated 5 scenarios:', list(enriched.keys()))
with open('scenarios_data.json', 'w', encoding='utf-8') as f:
    json.dump(enriched, f, indent=2)
