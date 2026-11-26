# Feedback Benchmark Design

This fixed diagnostic benchmark has 17 same-document states, five monitored API observations, and twelve states with no newly attributed monitored event. It is intended for controlled measurement of interaction-aware exploration, not as evidence that any strategy is superior.

Catalog produces a benign `getImageData` observation before several children. Studio produces a synthetic `toDataURL` observation before several children. These branches provide parent-local API feedback that FP-Guided can use, but the signals are not proof of tracking and may not lead to additional monitored behavior.

Catalog also leads to a later benign `getImageData` result, so following early API feedback can encounter another graphics operation without establishing fingerprinting. Help reaches a deeper synthetic `toDataURL` operation without prior monitored feedback. Studio Export reaches a deeper WebGL hardware query after a preceding signal. Account and other Help paths provide branches with no monitored behavior.

The fixture was defined before strategy evaluation. Ground truth is reserved for checks and offline evaluation; crawler scheduling never reads it.
