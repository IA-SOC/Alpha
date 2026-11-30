import { describe, expect, it } from 'vitest'

import { sampleCase } from '../../../test/fixtures'
import { isCritical, originalSeverity } from './severity'

describe('originalSeverity', () => {
  it('takes the Wazuh rule level with its field', () => {
    expect(originalSeverity(sampleCase.alerts[1].raw_alert)).toEqual({ field: 'rule.level', value: 8 })
  })

  it('reads Elastic severities nested or as flat dotted keys', () => {
    expect(originalSeverity({ kibana: { alert: { severity: 'high' } } })).toEqual({ field: 'kibana.alert.severity', value: 'high' })
    expect(originalSeverity({ 'kibana.alert.severity': 'low' })).toEqual({ field: 'kibana.alert.severity', value: 'low' })
    expect(originalSeverity({ event: { severity: 47 } })).toEqual({ field: 'event.severity', value: 47 })
  })

  it('looks inside the _source of an Elastic search hit', () => {
    expect(originalSeverity({ _index: 'alerts', _source: { 'kibana.alert.severity': 'high' } })).toEqual({
      field: '_source.kibana.alert.severity',
      value: 'high',
    })
  })

  it('gives nothing when the alert carries no severity', () => {
    expect(originalSeverity(sampleCase.alerts[0].raw_alert)).toBeUndefined()
    expect(originalSeverity({ rule: { level: null } })).toBeUndefined()
  })
})

describe('isCritical', () => {
  it('counts Wazuh levels 12 and up, as a number or a numeric string', () => {
    expect(isCritical({ rule: { level: 12 } })).toBe(true)
    expect(isCritical({ rule: { level: 15 } })).toBe(true)
    expect(isCritical({ rule: { level: '13' } })).toBe(true)
    expect(isCritical({ rule: { level: 11 } })).toBe(false)
    expect(isCritical(sampleCase.alerts[1].raw_alert)).toBe(false)
  })

  it('counts the Elastic critical label in any case, nested, flat or in _source', () => {
    expect(isCritical({ kibana: { alert: { severity: 'critical' } } })).toBe(true)
    expect(isCritical({ 'kibana.alert.rule.severity': 'Critical' })).toBe(true)
    expect(isCritical({ _source: { 'kibana.alert.severity': 'critical' } })).toBe(true)
    expect(isCritical({ kibana: { alert: { severity: 'high' } } })).toBe(false)
  })

  it('never guesses from a bare number or a missing severity', () => {
    expect(isCritical({ event: { severity: 99 } })).toBe(false)
    expect(isCritical(sampleCase.alerts[0].raw_alert)).toBe(false)
    expect(isCritical({ rule: { level: 'high' } })).toBe(false)
  })
})
