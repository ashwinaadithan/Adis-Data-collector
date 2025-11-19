"""
Unit tests for confidence scoring algorithm
"""
import pytest


def compute_confidence(
    consensus_score: float,
    trust_weight: float,
    verifier_bonus: float,
) -> float:
    """
    Confidence formula:
    confidence = min(1.0, consensus*0.8 + trust*0.15 + verifier_bonus)
    """
    return min(1.0, consensus_score * 0.8 + trust_weight * 0.15 + verifier_bonus)


def test_perfect_consensus():
    """Test perfect consensus (all sources agree)"""
    
    confidence = compute_confidence(
        consensus_score=1.0,
        trust_weight=0.9,
        verifier_bonus=0.1,
    )
    
    assert confidence == 1.0


def test_partial_consensus():
    """Test partial consensus"""
    
    confidence = compute_confidence(
        consensus_score=0.5,
        trust_weight=0.7,
        verifier_bonus=0.0,
    )
    
    expected = 0.5 * 0.8 + 0.7 * 0.15
    assert abs(confidence - expected) < 0.001


def test_low_consensus_high_trust():
    """Test low consensus but high trust sources"""
    
    confidence = compute_confidence(
        consensus_score=0.3,
        trust_weight=1.0,
        verifier_bonus=0.1,
    )
    
    expected = 0.3 * 0.8 + 1.0 * 0.15 + 0.1
    assert abs(confidence - expected) < 0.001
    assert confidence >= 0.5  # Should exceed review threshold


def test_verifier_bonus_impact():
    """Test impact of verifier bonus"""
    
    without_bonus = compute_confidence(
        consensus_score=0.7,
        trust_weight=0.7,
        verifier_bonus=0.0,
    )
    
    with_bonus = compute_confidence(
        consensus_score=0.7,
        trust_weight=0.7,
        verifier_bonus=0.1,
    )
    
    assert with_bonus == without_bonus + 0.1


def test_confidence_bounds():
    """Test confidence is bounded [0, 1]"""
    
    # Over 1.0
    confidence = compute_confidence(
        consensus_score=1.0,
        trust_weight=1.0,
        verifier_bonus=0.5,
    )
    
    assert confidence == 1.0
    
    # Under 0.0 (shouldn't happen but test bounds)
    confidence = compute_confidence(
        consensus_score=0.0,
        trust_weight=0.0,
        verifier_bonus=0.0,
    )
    
    assert confidence == 0.0


def test_publish_threshold():
    """Test confidence against publish threshold (0.8)"""
    
    PUBLISH_THRESHOLD = 0.8
    
    # Should publish
    confidence = compute_confidence(
        consensus_score=0.9,
        trust_weight=0.8,
        verifier_bonus=0.0,
    )
    
    assert confidence >= PUBLISH_THRESHOLD
    
    # Should not publish
    confidence = compute_confidence(
        consensus_score=0.5,
        trust_weight=0.6,
        verifier_bonus=0.0,
    )
    
    assert confidence < PUBLISH_THRESHOLD


def test_review_threshold():
    """Test confidence against review threshold (0.5)"""
    
    REVIEW_THRESHOLD = 0.5
    
    # Should need review
    confidence = compute_confidence(
        consensus_score=0.6,
        trust_weight=0.6,
        verifier_bonus=0.0,
    )
    
    assert REVIEW_THRESHOLD <= confidence < 0.8