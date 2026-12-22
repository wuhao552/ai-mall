package com.proactivecommerce.common.api;

import com.proactivecommerce.common.web.RequestIdFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.ConstraintViolation;
import jakarta.validation.ConstraintViolationException;
import java.net.URI;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.MessageSourceResolvable;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ProblemDetail;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.validation.BindException;
import org.springframework.validation.BindingResult;
import org.springframework.validation.FieldError;
import org.springframework.validation.method.ParameterValidationResult;
import org.springframework.web.ErrorResponseException;
import org.springframework.web.HttpMediaTypeNotAcceptableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingRequestHeaderException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

/**
 * Turns application and framework exceptions into RFC 9457 Problem Details
 * with a stable {@code code} and the current {@code requestId}.
 *
 * <p>Internal exception messages and stack traces are never included in the
 * response body.
 */
@RestControllerAdvice
public class ApiExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(ApiExceptionHandler.class);

    @ExceptionHandler(ApiException.class)
    public ResponseEntity<ProblemDetail> handleApiException(ApiException ex, HttpServletRequest request) {
        return response(ex.getCode(), ex.getDetail(), ex.getErrors(), request);
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ProblemDetail> handleMethodArgumentNotValid(
            MethodArgumentNotValidException ex, HttpServletRequest request) {
        return validationResponse(ex.getBindingResult(), request);
    }

    @ExceptionHandler(BindException.class)
    public ResponseEntity<ProblemDetail> handleBindException(BindException ex, HttpServletRequest request) {
        return validationResponse(ex.getBindingResult(), request);
    }

    @ExceptionHandler(HandlerMethodValidationException.class)
    public ResponseEntity<ProblemDetail> handleHandlerMethodValidation(
            HandlerMethodValidationException ex, HttpServletRequest request) {
        List<FieldViolation> errors = new ArrayList<>();
        for (ParameterValidationResult result : ex.getParameterValidationResults()) {
            String field = result.getMethodParameter().getParameterName();
            if (field == null) {
                field = "arg" + result.getMethodParameter().getParameterIndex();
            }
            for (MessageSourceResolvable error : result.getResolvableErrors()) {
                errors.add(new FieldViolation(field, messageOrDefault(error.getDefaultMessage())));
            }
        }
        for (MessageSourceResolvable error : ex.getCrossParameterValidationResults()) {
            errors.add(new FieldViolation("_global", messageOrDefault(error.getDefaultMessage())));
        }
        return validationResponse(errors, request);
    }

    @ExceptionHandler(ConstraintViolationException.class)
    public ResponseEntity<ProblemDetail> handleConstraintViolation(
            ConstraintViolationException ex, HttpServletRequest request) {
        List<FieldViolation> errors = ex.getConstraintViolations().stream()
                .map(violation -> new FieldViolation(
                        violation.getPropertyPath().toString(), messageOrDefault(violation.getMessage())))
                .toList();
        return validationResponse(errors, request);
    }

    @ExceptionHandler(MissingServletRequestParameterException.class)
    public ResponseEntity<ProblemDetail> handleMissingParameter(
            MissingServletRequestParameterException ex, HttpServletRequest request) {
        return validationResponse(
                List.of(new FieldViolation(ex.getParameterName(), "缺少必需的请求参数")), request);
    }

    @ExceptionHandler(MissingRequestHeaderException.class)
    public ResponseEntity<ProblemDetail> handleMissingHeader(
            MissingRequestHeaderException ex, HttpServletRequest request) {
        return validationResponse(
                List.of(new FieldViolation(ex.getHeaderName(), "缺少必需的请求头")), request);
    }

    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ProblemDetail> handleTypeMismatch(
            MethodArgumentTypeMismatchException ex, HttpServletRequest request) {
        return validationResponse(
                List.of(new FieldViolation(ex.getName(), "参数类型不正确")), request);
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ProblemDetail> handleUnreadableBody(
            HttpMessageNotReadableException ex, HttpServletRequest request) {
        return response(ApiErrorCode.VALIDATION_FAILED, "请求体格式不正确", List.of(), request);
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<ProblemDetail> handleMethodNotSupported(
            HttpRequestMethodNotSupportedException ex, HttpServletRequest request) {
        return response(ApiErrorCode.METHOD_NOT_ALLOWED, "该请求方法不受支持", List.of(), request);
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    public ResponseEntity<ProblemDetail> handleMediaTypeNotSupported(
            HttpMediaTypeNotSupportedException ex, HttpServletRequest request) {
        return response(ApiErrorCode.UNSUPPORTED_MEDIA_TYPE, "请求的 Content-Type 不受支持", List.of(), request);
    }

    @ExceptionHandler(HttpMediaTypeNotAcceptableException.class)
    public ResponseEntity<ProblemDetail> handleMediaTypeNotAcceptable(
            HttpMediaTypeNotAcceptableException ex, HttpServletRequest request) {
        return response(ApiErrorCode.NOT_ACCEPTABLE, "无法生成客户端可接受的响应", List.of(), request);
    }

    @ExceptionHandler({NoHandlerFoundException.class, NoResourceFoundException.class})
    public ResponseEntity<ProblemDetail> handleNotFound(Exception ex, HttpServletRequest request) {
        return response(ApiErrorCode.NOT_FOUND, "请求的资源不存在", List.of(), request);
    }

    @ExceptionHandler(ErrorResponseException.class)
    public ResponseEntity<ProblemDetail> handleErrorResponse(
            ErrorResponseException ex, HttpServletRequest request) {
        ApiErrorCode code = ApiErrorCode.fromStatus(ex.getStatusCode().value());
        return response(code, code.defaultDetail(), List.of(), request);
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ProblemDetail> handleUnexpected(Exception ex, HttpServletRequest request) {
        String requestId = RequestIdFilter.getOrCreate(request);
        log.error("Unhandled exception requestId={} method={} path={}",
                requestId, request.getMethod(), request.getRequestURI(), ex);
        return response(ApiErrorCode.INTERNAL_ERROR, null, List.of(), request);
    }

    private ResponseEntity<ProblemDetail> validationResponse(BindingResult bindingResult,
            HttpServletRequest request) {
        List<FieldViolation> errors = bindingResult.getAllErrors().stream()
                .map(error -> new FieldViolation(
                        error instanceof FieldError fieldError ? fieldError.getField() : error.getObjectName(),
                        messageOrDefault(error.getDefaultMessage())))
                .toList();
        return validationResponse(errors, request);
    }

    private ResponseEntity<ProblemDetail> validationResponse(List<FieldViolation> errors,
            HttpServletRequest request) {
        return response(ApiErrorCode.VALIDATION_FAILED, "请求参数校验失败", errors, request);
    }

    private ResponseEntity<ProblemDetail> response(ApiErrorCode code, String detail,
            List<FieldViolation> errors, HttpServletRequest request) {
        String effectiveDetail = detail == null || detail.isBlank() ? code.defaultDetail() : detail;
        ProblemDetail problem = ProblemDetail.forStatusAndDetail(code.status(), effectiveDetail);
        problem.setType(code.type());
        problem.setTitle(code.title());
        problem.setInstance(URI.create(request.getRequestURI()));
        problem.setProperty("code", code.name());
        problem.setProperty("requestId", RequestIdFilter.getOrCreate(request));
        if (!errors.isEmpty()) {
            problem.setProperty("errors", errors);
        }
        return ResponseEntity.status(code.status())
                .contentType(MediaType.APPLICATION_PROBLEM_JSON)
                .body(problem);
    }

    private static String messageOrDefault(String message) {
        return message == null || message.isBlank() ? "参数不合法" : message;
    }
}
