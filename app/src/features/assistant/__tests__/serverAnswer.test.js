import assert from 'node:assert/strict'
import { test } from 'node:test'
import { answerFromServer, pageUrl, pagesLabel, splitCitations } from '../serverAnswer.js'

test('a records answer from the server has the shape the chat shows, and no document', () => {
  const answer = answerFromServer({ title: 'Tasks', lines: ['2 tasks.'], table: { columns: ['ID'], rows: [['TL-001']] }, sources: ['TL-001'], access: 'confidential' })
  assert.deepEqual(answer, {
    title: 'Tasks', lines: ['2 tasks.'], bullets: [], table: { columns: ['ID'], rows: [['TL-001']] },
    sources: ['TL-001'], access: 'confidential', followUps: [], photos: [], document: null,
  })
})

test('a document answer keeps its citations beside the records, untouched', () => {
  const document = { text: 'A permit is needed [1].', found: true, citations: [{ n: 1, title: 'Water Act 2013', page_start: 14, page_end: 14 }] }
  assert.equal(answerFromServer({ title: 'Water Act', lines: [], document }).document, document)
})

test('missing fields from an older server fall back to safe values', () => {
  const answer = answerFromServer({})
  assert.equal(answer.title, 'Answer')
  assert.deepEqual([answer.lines, answer.bullets, answer.sources, answer.access], [[], [], [], 'public'])
})

test('the numbers in a document answer are cut out so they can be shown as marks', () => {
  assert.deepEqual(splitCitations('Needs a permit [1]. Fines apply [2][3].', [1, 2, 3]), [
    { text: 'Needs a permit ' }, { cite: 1 }, { text: '. Fines apply ' }, { cite: 2 }, { cite: 3 }, { text: '.' },
  ])
  assert.deepEqual(splitCitations('No marks here.', [1]), [{ text: 'No marks here.' }])
  assert.deepEqual(splitCitations('', [1]), [])
  assert.deepEqual(splitCitations(undefined, [1]), [])
})

test('only the numbers of real sources become marks; other brackets stay in the text', () => {
  assert.deepEqual(splitCitations('Section [5] says [sic] [1]', [1]), [{ text: 'Section [5] says [sic] ' }, { cite: 1 }])
  assert.deepEqual(splitCitations('A fact [2].', []), [{ text: 'A fact [2].' }])
  assert.deepEqual(splitCitations('A fact [2].'), [{ text: 'A fact [2].' }])
})

test('a source shows one page or a range, and opens at its first page', () => {
  assert.equal(pagesLabel({ page_start: 14, page_end: 14 }), 'p. 14')
  assert.equal(pagesLabel({ page_start: 3, page_end: 5 }), 'pp. 3–5')
  assert.equal(pageUrl('blob:http://x/abc', 14), 'blob:http://x/abc#page=14')
})
